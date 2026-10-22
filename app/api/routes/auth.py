from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
# Formulaire OAuth2 standard : champs "username" (ici l'e-mail) et "password".
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.api.deps import CurrentUser, SessionDep
from app.core.security import create_access_token, verify_password
from app.models import User
from app.schemas.token import Token
from app.schemas.user import UserRead

# Toutes les routes de ce fichier commencent par /auth.
# Pas de route /register : dans une entreprise, ce sont les RH qui créent les comptes (voir users.py).
router = APIRouter(prefix="/auth", tags=["Authentification"])


# POST /auth/login : échange e-mail + mot de passe contre un JWT.
@router.post("/login", response_model=Token)
def login(form_data: Annotated[OAuth2PasswordRequestForm, Depends()], db: SessionDep):
    # On cherche le compte par e-mail (le champ s'appelle "username" dans la norme OAuth2).
    user = db.scalar(select(User).where(User.email == form_data.username))
    # Même réponse si l'e-mail est inconnu ou si le mot de passe est faux.
    if user is None or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou mot de passe incorrect",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # Compte désactivé par les RH (ex. salarié parti).
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Compte désactivé")
    # Le token contient l'id de l'utilisateur dans "sub".
    return Token(access_token=create_access_token(user.id))


# GET /auth/me : profil de l'utilisateur connecté, y compris son solde de congés.
@router.get("/me", response_model=UserRead)
def read_me(current_user: CurrentUser):
    return current_user
