# Règles métier des congés, regroupées hors des routes.
# Les routes (api/routes/leave_requests.py) s'occupent du HTTP ; ce fichier s'occupe du "métier".

# timedelta : une durée (ici, 1 jour) que l'on ajoute à une date.
from datetime import date, timedelta

# func : fonctions SQL (SUM, COALESCE...).
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import LeaveRequest, LeaveStatus, Role, User

# Statuts qui "occupent" une période : une demande refusée ou annulée ne bloque plus rien.
# Un tuple (entre parenthèses) est une liste non modifiable.
ACTIVE_STATUSES = (LeaveStatus.PENDING, LeaveStatus.APPROVED)


# Compte les jours OUVRÉS (lundi -> vendredi) entre deux dates, bornes incluses.
# Fonction "pure" : elle ne dépend que de ses arguments (pas de base, pas de HTTP),
# c'est donc la plus simple à tester (voir tests/test_leave_rules.py).
# Limite assumée : les jours fériés ne sont pas déduits.
def count_business_days(start: date, end: date) -> int:
    # Compteur de jours ouvrés.
    days = 0
    # On part du premier jour...
    current = start
    # ...et on avance jour par jour jusqu'au dernier (inclus).
    while current <= end:
        # weekday() : 0 = lundi, 1 = mardi, ..., 5 = samedi, 6 = dimanche.
        if current.weekday() < 5:
            days += 1
        # Jour suivant.
        current += timedelta(days=1)
    return days


# Le "reviewer" a-t-il le droit de valider ou refuser cette demande ?
def can_review(reviewer: User, leave_request: LeaveRequest) -> bool:
    # Règle n°1 : personne ne valide sa propre demande (même pas les RH).
    if leave_request.employee_id == reviewer.id:
        return False
    # Règle n°2 : les RH peuvent valider les demandes de tout le monde.
    if reviewer.role == Role.HR:
        return True
    # Règle n°3 : un manager valide uniquement les demandes des membres de SON équipe.
    # leave_request.employee charge l'employé (relationship) pour lire son manager_id.
    return reviewer.role == Role.MANAGER and leave_request.employee.manager_id == reviewer.id


# L'utilisateur a-t-il le droit de VOIR cette demande ?
def can_view(user: User, leave_request: LeaveRequest) -> bool:
    # Le demandeur lui-même, ou quelqu'un qui a le droit de la valider (son manager, les RH).
    return leave_request.employee_id == user.id or can_review(user, leave_request)


# L'employé a-t-il déjà une demande active qui chevauche la période [start, end] ?
def has_overlap(db: Session, employee_id: int, start: date, end: date) -> bool:
    # Deux périodes [A_début, A_fin] et [B_début, B_fin] se chevauchent si et seulement si
    # A_début <= B_fin ET A_fin >= B_début. (Dessine deux segments sur une ligne pour t'en convaincre.)
    query = (
        # On ne sélectionne que l'id : on veut juste savoir s'il existe AU MOINS une ligne.
        select(LeaveRequest.id)
        # Plusieurs conditions séparées par des virgules dans where() = conditions reliées par AND.
        .where(
            LeaveRequest.employee_id == employee_id,
            # in_() : la colonne vaut l'une des valeurs du tuple (SQL : status IN ('pending', 'approved')).
            LeaveRequest.status.in_(ACTIVE_STATUSES),
            LeaveRequest.start_date <= end,
            LeaveRequest.end_date >= start,
        )
        # Une seule ligne suffit pour répondre.
        .limit(1)
    )
    # scalar() renvoie None s'il n'y a aucune ligne.
    return db.scalar(query) is not None


# Total des jours des demandes EN ATTENTE de l'employé (déjà "réservés" mais pas encore décomptés).
def pending_days(db: Session, employee_id: int) -> int:
    # func.sum(...) => SUM(days) en SQL. Sur zéro ligne, SUM renvoie NULL :
    # func.coalesce(x, 0) remplace ce NULL par 0 (COALESCE renvoie le premier argument non NULL).
    query = select(func.coalesce(func.sum(LeaveRequest.days), 0)).where(
        LeaveRequest.employee_id == employee_id,
        LeaveRequest.status == LeaveStatus.PENDING,
    )
    return db.scalar(query)
