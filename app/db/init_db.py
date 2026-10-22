from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
# Importer depuis app.models charge TOUS les modèles (donc toutes les tables de Base.metadata).
from app.models import Role, User


# Prépare la base au démarrage de l'API.
def init_db() -> None:
    # Crée les tables (et les types ENUM PostgreSQL) qui n'existent pas encore.
    # Pour faire évoluer un schéma existant, on utiliserait des migrations (Alembic).
    Base.metadata.create_all(bind=engine)

    # Sans compte RH configuré dans .env, on s'arrête là.
    if not settings.FIRST_HR_EMAIL or not settings.FIRST_HR_PASSWORD:
        return

    # Session ouverte à la main (on n'est pas dans une requête HTTP).
    with SessionLocal() as db:
        # Le compte RH existe-t-il déjà ? (oui dès le 2e démarrage)
        hr = db.scalar(select(User).where(User.email == settings.FIRST_HR_EMAIL))
        if hr is None:
            # Premier compte de l'application : c'est lui qui créera tous les autres.
            db.add(
                User(
                    email=settings.FIRST_HR_EMAIL,
                    full_name="Service RH",
                    hashed_password=hash_password(settings.FIRST_HR_PASSWORD),
                    role=Role.HR,
                    leave_balance=settings.DEFAULT_LEAVE_BALANCE,
                )
            )
            db.commit()
