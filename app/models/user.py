# enum : pour définir la liste fermée des rôles possibles.
import enum
from datetime import datetime

# Enum (SQLAlchemy) : colonne limitée à une liste de valeurs ; ForeignKey : clé étrangère.
from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


# Les trois rôles de l'application. Hériter de str => sérialisable directement en JSON.
class Role(str, enum.Enum):
    # Employé : pose ses propres demandes de congés.
    EMPLOYEE = "employee"
    # Manager : employé qui valide aussi les demandes de SON équipe.
    MANAGER = "manager"
    # Ressources humaines : voient et valident tout, et gèrent les comptes.
    HR = "hr"


# Table des utilisateurs (tous les salariés, quel que soit leur rôle).
class User(Base):
    __tablename__ = "users"

    # Clé primaire auto-incrémentée.
    id: Mapped[int] = mapped_column(primary_key=True)
    # E-mail unique et indexé (sert d'identifiant de connexion).
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    # Nom complet (obligatoire ici : il apparaît dans les demandes).
    full_name: Mapped[str] = mapped_column(String(255))
    # Empreinte du mot de passe (jamais le mot de passe en clair).
    hashed_password: Mapped[str] = mapped_column(String(255))

    # Rôle de l'utilisateur, stocké dans un type ENUM PostgreSQL "user_role".
    # values_callable : on stocke les valeurs ("employee") et non les noms ("EMPLOYEE").
    role: Mapped[Role] = mapped_column(
        Enum(Role, name="user_role", values_callable=lambda e: [m.value for m in e]),
        default=Role.EMPLOYEE,
    )

    # AUTO-RÉFÉRENCE : clé étrangère vers la MÊME table "users" => l'id du manager de cet employé.
    # ondelete="SET NULL" : si le manager est supprimé, ses employés n'ont simplement plus de manager.
    manager_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    # Solde de congés restant, en jours ouvrés. Il baisse quand une demande est validée.
    leave_balance: Mapped[int] = mapped_column(default=25)
    # Compte actif ? (un compte désactivé ne peut plus se connecter).
    is_active: Mapped[bool] = mapped_column(default=True)
    # Date de création, remplie par PostgreSQL.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relation vers le manager (un seul objet User, ou None).
    # remote_side=[id] : dans une auto-référence, SQLAlchemy ne sait pas quel côté est le "parent".
    # On lui indique que la colonne "id" est du côté distant (le manager) : user.manager_id -> manager.id.
    manager: Mapped["User | None"] = relationship(back_populates="team", remote_side=[id])

    # Relation inverse : la liste des employés dont cet utilisateur est le manager.
    team: Mapped[list["User"]] = relationship(back_populates="manager")
