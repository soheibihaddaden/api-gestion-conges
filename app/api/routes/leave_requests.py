from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
# or_ : condition OU en SQL.
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, SessionDep, get_current_user
from app.models import LeaveRequest, LeaveStatus, Role, User
from app.schemas.leave_request import LeaveRequestCreate, LeaveRequestRead, ReviewDecision
# Les règles métier, écrites à part dans la couche "services".
from app.services.leave_rules import (
    can_review,
    can_view,
    count_business_days,
    has_overlap,
    pending_days,
)

# Toutes les routes exigent d'être connecté ; les droits plus fins sont vérifiés dans chaque route.
router = APIRouter(
    prefix="/leave-requests",
    tags=["Demandes de congés"],
    dependencies=[Depends(get_current_user)],
)


# Récupère une demande ou répond 404. lock=True verrouille la ligne (SELECT ... FOR UPDATE)
# jusqu'au commit, pour qu'aucune autre requête ne la modifie en même temps.
def get_leave_request_or_404(db: Session, request_id: int, lock: bool = False) -> LeaveRequest:
    query = select(LeaveRequest).where(LeaveRequest.id == request_id)
    if lock:
        query = query.with_for_update()
    leave_request = db.scalar(query)
    if leave_request is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demande introuvable")
    return leave_request


# Vérifications communes à la validation et au refus d'une demande.
def check_can_decide(reviewer: User, leave_request: LeaveRequest) -> None:
    # Pas le bon manager, ou sa propre demande => 403.
    if not can_review(reviewer, leave_request):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous ne pouvez pas décider de cette demande",
        )
    # On ne revient pas sur une décision déjà prise => 409 (conflit avec l'état actuel).
    if leave_request.status != LeaveStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Seule une demande en attente peut être validée ou refusée",
        )


# POST /leave-requests : l'utilisateur connecté pose une demande POUR LUI-MÊME.
@router.post("", response_model=LeaveRequestRead, status_code=status.HTTP_201_CREATED)
def create_leave_request(leave_in: LeaveRequestCreate, db: SessionDep, current_user: CurrentUser):
    # date.today() : la date du jour. On ne pose pas de congé dans le passé.
    if leave_in.start_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Impossible de poser un congé dans le passé",
        )
    # Nombre de jours ouvrés de la période.
    days = count_business_days(leave_in.start_date, leave_in.end_date)
    # Ex. un samedi + un dimanche => 0 jour ouvré : demande sans objet.
    if days == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La période ne contient aucun jour ouvré",
        )
    # Pas deux demandes actives sur des périodes qui se chevauchent.
    if has_overlap(db, current_user.id, leave_in.start_date, leave_in.end_date):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cette période chevauche une demande déjà en attente ou validée",
        )
    # Solde disponible = solde restant - jours déjà demandés et encore en attente.
    # Sans cette soustraction, on pourrait poser 3 demandes de 20 jours avec un solde de 25.
    available = current_user.leave_balance - pending_days(db, current_user.id)
    if days > available:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Solde insuffisant : {days} jour(s) demandé(s), {available} disponible(s)",
        )
    # Création de la demande (statut "pending" par défaut, voir le modèle).
    leave_request = LeaveRequest(
        # ** déplie le dict {"start_date": ..., "end_date": ..., "reason": ...} en arguments nommés.
        **leave_in.model_dump(),
        employee_id=current_user.id,
        days=days,
    )
    db.add(leave_request)
    db.commit()
    db.refresh(leave_request)
    return leave_request


# GET /leave-requests : la liste dépend du RÔLE de l'utilisateur connecté.
@router.get("", response_model=list[LeaveRequestRead])
def list_leave_requests(
    db: SessionDep,
    current_user: CurrentUser,
    # Le paramètre d'URL s'appelle "status" (?status=pending), mais ce nom est déjà pris par
    # le module "status" de FastAPI importé plus haut. alias="status" permet d'utiliser un autre
    # nom de variable Python (status_filter) tout en gardant "status" dans l'URL.
    status_filter: Annotated[LeaveStatus | None, Query(alias="status")] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    query = select(LeaveRequest)
    # Employé : uniquement ses propres demandes.
    if current_user.role == Role.EMPLOYEE:
        query = query.where(LeaveRequest.employee_id == current_user.id)
    # Manager : ses demandes + celles de son équipe.
    elif current_user.role == Role.MANAGER:
        query = (
            # JOIN avec la table users en suivant la relation LeaveRequest.employee,
            # pour pouvoir filtrer sur User.manager_id (une colonne de l'AUTRE table).
            query.join(LeaveRequest.employee)
            .where(
                or_(
                    LeaveRequest.employee_id == current_user.id,
                    User.manager_id == current_user.id,
                )
            )
        )
    # RH : aucun filtre, ils voient tout. (Pas besoin de "else" : on ne fait rien.)
    if status_filter is not None:
        query = query.where(LeaveRequest.status == status_filter)
    # Les plus récentes d'abord.
    query = query.order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc())
    return db.scalars(query.offset(skip).limit(limit)).all()


# GET /leave-requests/{request_id} : une demande, si on a le droit de la voir.
@router.get("/{request_id}", response_model=LeaveRequestRead)
def read_leave_request(request_id: int, db: SessionDep, current_user: CurrentUser):
    leave_request = get_leave_request_or_404(db, request_id)
    if not can_view(current_user, leave_request):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès refusé")
    return leave_request


# POST /leave-requests/{request_id}/approve : validation par le manager de l'employé ou les RH.
# On utilise POST sur une "action" (/approve) plutôt qu'un PATCH du statut : chaque action
# a ses propres règles, c'est plus lisible et plus sûr.
@router.post("/{request_id}/approve", response_model=LeaveRequestRead)
def approve_leave_request(
    request_id: int,
    db: SessionDep,
    current_user: CurrentUser,
    # Corps facultatif : "| None = None" => le client peut ne rien envoyer du tout.
    decision: ReviewDecision | None = None,
):
    # Verrou sur la demande : deux validations simultanées ne peuvent pas décompter deux fois.
    leave_request = get_leave_request_or_404(db, request_id, lock=True)
    check_can_decide(current_user, leave_request)
    # Verrou aussi sur l'employé, car on va modifier son solde.
    # db.get(..., with_for_update=True) => SELECT ... FROM users WHERE id = ... FOR UPDATE
    employee = db.get(User, leave_request.employee_id, with_for_update=True)
    # Le solde a pu baisser depuis la demande (ex. ajusté par les RH) : on revérifie.
    if leave_request.days > employee.leave_balance:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solde de l'employé insuffisant pour valider cette demande",
        )
    # Les jours sont décomptés du solde au moment de la validation.
    employee.leave_balance -= leave_request.days
    # Mise à jour de la demande.
    leave_request.status = LeaveStatus.APPROVED
    leave_request.reviewer_id = current_user.id
    # datetime.now(timezone.utc) : date et heure actuelles en UTC.
    leave_request.reviewed_at = datetime.now(timezone.utc)
    # Opérateur ternaire : le commentaire si un corps a été envoyé, sinon None.
    leave_request.review_comment = decision.comment if decision else None
    # Un seul commit : solde ET statut changent ensemble, ou pas du tout (transaction).
    db.commit()
    db.refresh(leave_request)
    return leave_request


# POST /leave-requests/{request_id}/reject : refus (le solde n'est pas touché).
@router.post("/{request_id}/reject", response_model=LeaveRequestRead)
def reject_leave_request(
    request_id: int,
    db: SessionDep,
    current_user: CurrentUser,
    decision: ReviewDecision | None = None,
):
    leave_request = get_leave_request_or_404(db, request_id, lock=True)
    check_can_decide(current_user, leave_request)
    leave_request.status = LeaveStatus.REJECTED
    leave_request.reviewer_id = current_user.id
    leave_request.reviewed_at = datetime.now(timezone.utc)
    leave_request.review_comment = decision.comment if decision else None
    db.commit()
    db.refresh(leave_request)
    return leave_request


# POST /leave-requests/{request_id}/cancel : l'employé annule SA demande.
@router.post("/{request_id}/cancel", response_model=LeaveRequestRead)
def cancel_leave_request(request_id: int, db: SessionDep, current_user: CurrentUser):
    leave_request = get_leave_request_or_404(db, request_id, lock=True)
    # Seul le demandeur peut annuler.
    if leave_request.employee_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Seul le demandeur peut annuler sa demande",
        )
    # Demande en attente : annulation simple (aucun jour n'avait été décompté).
    if leave_request.status == LeaveStatus.PENDING:
        leave_request.status = LeaveStatus.CANCELLED
    # Demande validée mais pas encore commencée : on annule ET on rend les jours.
    elif leave_request.status == LeaveStatus.APPROVED and leave_request.start_date > date.today():
        leave_request.status = LeaveStatus.CANCELLED
        current_user.leave_balance += leave_request.days
    # Déjà refusée, déjà annulée, ou congé déjà commencé : impossible.
    else:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cette demande ne peut plus être annulée",
        )
    db.commit()
    db.refresh(leave_request)
    return leave_request
