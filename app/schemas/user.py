from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

# On réutilise l'enum des rôles du modèle : une seule source de vérité.
from app.models.user import Role


# Corps de POST /users : seuls les RH créent les comptes (pas d'inscription libre dans une entreprise).
class UserCreate(BaseModel):
    email: EmailStr
    # Mot de passe initial, en clair uniquement à l'entrée de l'API.
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)
    # Rôle facultatif : "employee" par défaut. Pydantic refuse toute valeur hors de l'enum (422).
    role: Role = Role.EMPLOYEE
    # Id du manager de cet employé (facultatif).
    manager_id: int | None = None
    # Solde initial facultatif : s'il est absent, l'API utilisera DEFAULT_LEAVE_BALANCE.
    leave_balance: int | None = Field(default=None, ge=0)


# Corps de PATCH /users/{id} : modification partielle par les RH.
class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    role: Role | None = None
    # null est autorisé ici : il signifie "retirer le manager".
    manager_id: int | None = None
    leave_balance: int | None = Field(default=None, ge=0)
    is_active: bool | None = None

    # Ces champs peuvent être ABSENTS (non modifiés) mais pas explicitement null,
    # car leurs colonnes sont NOT NULL en base (voir le même principe dans le projet stock).
    @field_validator("full_name", "role", "leave_balance", "is_active")
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError("ce champ ne peut pas être null")
        return value


# Réponse renvoyée au client (sans mot de passe ni hash).
class UserRead(BaseModel):
    # Permet de construire ce schéma depuis un objet SQLAlchemy.
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    role: Role
    manager_id: int | None
    leave_balance: int
    is_active: bool
    created_at: datetime
