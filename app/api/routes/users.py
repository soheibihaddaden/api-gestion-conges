from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import SessionDep, require_roles
from app.core.config import settings
from app.core.security import hash_password
from app.models import Role, User
from app.schemas.user import UserCreate, UserRead, UserUpdate

# require_roles(Role.HR) construit une dépendance "il faut être RH".
# Placée au niveau du routeur, elle protège TOUTES les routes de ce fichier.
router = APIRouter(
    prefix="/users",
    tags=["Utilisateurs (RH)"],
    dependencies=[Depends(require_roles(Role.HR))],
)


# Récupère un utilisateur ou répond 404.
def get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Utilisateur introuvable")
    return user


# Vérifie que l'id fourni désigne bien quelqu'un qui peut être manager (rôle manager ou RH).
def check_manager(db: Session, manager_id: int) -> None:
    manager = db.get(User, manager_id)
    # "not in (a, b)" : le rôle n'est ni manager ni RH.
    if manager is None or manager.role not in (Role.MANAGER, Role.HR):
        # 400 : la requête est mal formée du point de vue métier.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="manager_id doit désigner un utilisateur ayant le rôle manager ou RH",
        )


# POST /users : création d'un compte par les RH.
@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(user_in: UserCreate, db: SessionDep):
    # E-mail déjà pris => 409.
    if db.scalar(select(User).where(User.email == user_in.email)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cet e-mail est déjà utilisé")
    # Si un manager est indiqué, il doit être valide.
    if user_in.manager_id is not None:
        check_manager(db, user_in.manager_id)
    user = User(
        email=user_in.email,
        full_name=user_in.full_name,
        hashed_password=hash_password(user_in.password),
        role=user_in.role,
        manager_id=user_in.manager_id,
        # Opérateur ternaire : "A if condition else B". Solde fourni, sinon valeur de la config.
        leave_balance=(
            user_in.leave_balance
            if user_in.leave_balance is not None
            else settings.DEFAULT_LEAVE_BALANCE
        ),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# GET /users : liste des comptes, filtrable par rôle (?role=manager), paginée.
@router.get("", response_model=list[UserRead])
def list_users(
    db: SessionDep,
    # Filtre facultatif : FastAPI n'accepte que les valeurs de l'enum Role (sinon 422).
    role: Role | None = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    query = select(User)
    if role is not None:
        query = query.where(User.role == role)
    # Tri alphabétique par nom, puis pagination.
    query = query.order_by(User.full_name, User.id).offset(skip).limit(limit)
    return db.scalars(query).all()


# GET /users/{user_id} : un compte.
@router.get("/{user_id}", response_model=UserRead)
def read_user(user_id: int, db: SessionDep):
    return get_user_or_404(db, user_id)


# PATCH /users/{user_id} : changer le rôle, le manager, le solde, activer/désactiver...
@router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: int, user_in: UserUpdate, db: SessionDep):
    user = get_user_or_404(db, user_id)
    # Seulement les champs envoyés par le client.
    update_data = user_in.model_dump(exclude_unset=True)
    # .get("manager_id") vaut None si la clé est absente OU si le client a envoyé null.
    new_manager_id = update_data.get("manager_id")
    if new_manager_id is not None:
        # Personne ne peut être son propre manager.
        if new_manager_id == user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Un utilisateur ne peut pas être son propre manager",
            )
        check_manager(db, new_manager_id)
    # Application des modifications sur l'objet, puis UPDATE en base.
    for field, value in update_data.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user
