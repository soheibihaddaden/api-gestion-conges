from datetime import date, datetime
# Self : type qui signifie "une instance de la classe elle-même" (Python 3.11+).
from typing import Self

# model_validator : validation qui porte sur PLUSIEURS champs à la fois.
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.leave_request import LeaveStatus


# Corps de POST /leave-requests. Pydantic convertit le texte "2026-10-26" en objet date.
class LeaveRequestCreate(BaseModel):
    start_date: date
    end_date: date
    reason: str | None = Field(default=None, max_length=500)

    # mode="after" : ce validateur s'exécute APRÈS la validation de chaque champ, et reçoit
    # l'objet complet (self). On peut donc comparer deux champs entre eux, ce qu'un
    # field_validator (qui ne voit qu'un champ) ne permet pas.
    @model_validator(mode="after")
    def check_dates_order(self) -> Self:
        if self.end_date < self.start_date:
            # Transformé par FastAPI en réponse 422 avec ce message.
            raise ValueError("la date de fin doit être égale ou postérieure à la date de début")
        # Un model_validator "after" doit renvoyer l'objet.
        return self


# Corps (facultatif) de POST /leave-requests/{id}/approve et /reject.
class ReviewDecision(BaseModel):
    # Commentaire de la personne qui décide, ex. "Bonnes vacances !".
    comment: str | None = Field(default=None, max_length=500)


# Réponse renvoyée au client.
class LeaveRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    start_date: date
    end_date: date
    days: int
    reason: str | None
    status: LeaveStatus
    reviewer_id: int | None
    review_comment: str | None
    reviewed_at: datetime | None
    created_at: datetime
