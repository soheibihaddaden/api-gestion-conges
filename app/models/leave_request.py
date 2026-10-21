import enum
# date : un jour sans heure (ex. 2026-10-20) ; datetime : un jour + une heure.
from datetime import date, datetime
from typing import TYPE_CHECKING

# CheckConstraint : règle vérifiée par PostgreSQL lui-même à chaque INSERT/UPDATE.
from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# Import pour le typage uniquement (évite un import circulaire).
if TYPE_CHECKING:
    from app.models.user import User


# Cycle de vie d'une demande de congés.
class LeaveStatus(str, enum.Enum):
    # En attente de décision (état de départ).
    PENDING = "pending"
    # Acceptée : les jours sont retirés du solde.
    APPROVED = "approved"
    # Refusée par le manager ou les RH.
    REJECTED = "rejected"
    # Annulée par l'employé lui-même.
    CANCELLED = "cancelled"


# Une demande de congés : qui, du quand au quand, combien de jours, et où en est la décision.
class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    # Filets de sécurité au niveau de la base : même avec un bug Python, PostgreSQL refusera
    # une date de fin avant la date de début, ou une demande de 0 jour.
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_leave_requests_dates_order"),
        CheckConstraint("days > 0", name="ck_leave_requests_days_positive"),
    )

    # Clé primaire.
    id: Mapped[int] = mapped_column(primary_key=True)

    # L'employé qui demande le congé. ondelete="CASCADE" : ses demandes partent avec lui.
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )

    # Premier et dernier jour de congé (inclus). Mapped[date] => type SQL DATE (sans heure).
    start_date: Mapped[date]
    end_date: Mapped[date]

    # Nombre de jours OUVRÉS (du lundi au vendredi) de la période, calculé par l'API.
    # On le stocke pour ne pas avoir à le recalculer et pour garder la trace exacte de ce qui a été décompté.
    days: Mapped[int]

    # Motif facultatif (ex. "Vacances d'été").
    reason: Mapped[str | None] = mapped_column(String(500))

    # Statut de la demande ; indexé car on filtre souvent dessus (ex. toutes les demandes "pending").
    status: Mapped[LeaveStatus] = mapped_column(
        Enum(LeaveStatus, name="leave_status", values_callable=lambda e: [m.value for m in e]),
        default=LeaveStatus.PENDING,
        index=True,
    )

    # Qui a pris la décision (manager ou RH). NULL tant que la demande est en attente.
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # Commentaire facultatif de la personne qui décide (ex. "Période trop chargée").
    review_comment: Mapped[str | None] = mapped_column(String(500))
    # Date et heure de la décision.
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Date de création de la demande.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # DEUX clés étrangères pointent vers la table users (employee_id et reviewer_id) :
    # SQLAlchemy ne peut pas deviner laquelle utiliser pour chaque relation.
    # foreign_keys=[...] lui dit explicitement quelle colonne relie quelle relation.
    employee: Mapped["User"] = relationship(foreign_keys=[employee_id])
    reviewer: Mapped["User | None"] = relationship(foreign_keys=[reviewer_id])
