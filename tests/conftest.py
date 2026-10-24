# Fixtures partagées par tous les tests (PyTest charge ce fichier automatiquement).
# Même principe que dans le projet stock : un VRAI PostgreSQL, une base de test séparée
# ("conges_db_test") créée automatiquement, et chaque test isolé dans une transaction annulée.
# Pré-requis : docker compose up -d db

import os
from collections.abc import Callable, Generator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Role, User

# Base de test : variable TEST_DATABASE_URL, sinon les identifiants de .env.example (port 5434).
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://conges:conges_password@localhost:5434/conges_db_test",
)


# Crée la base de test si elle n'existe pas (connexion à la base d'administration "postgres").
def create_test_database(url: str) -> None:
    url_obj = make_url(url)
    # AUTOCOMMIT : CREATE DATABASE ne peut pas s'exécuter dans une transaction.
    admin_engine = create_engine(url_obj.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as connection:
            exists = connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": url_obj.database},
            )
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{url_obj.database}"'))
    except OperationalError:
        # Message clair si la base Docker n'est pas démarrée.
        pytest.exit(
            "PostgreSQL est injoignable. Lance d'abord la base avec : docker compose up -d db",
            returncode=1,
        )
    finally:
        admin_engine.dispose()


# Une seule fois pour toute la session de tests : création de la base et des tables.
@pytest.fixture(scope="session")
def engine() -> Generator[Engine, None, None]:
    create_test_database(TEST_DATABASE_URL)
    test_engine = create_engine(TEST_DATABASE_URL)
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield test_engine
    test_engine.dispose()


# Pour CHAQUE test : une transaction extérieure annulée à la fin (la base redevient vide).
@pytest.fixture
def db(engine: Engine) -> Generator[Session, None, None]:
    connection = engine.connect()
    transaction = connection.begin()
    # Les commit() des routes ne valident qu'un SAVEPOINT à l'intérieur de notre transaction.
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    transaction.rollback()
    connection.close()


# Client HTTP de test : get_db est remplacé par la session de test.
@pytest.fixture
def client(db: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = override_get_db
    # Sans "with" : le lifespan (init_db sur la base de développement) n'est pas lancé.
    yield TestClient(app)
    app.dependency_overrides.clear()


# FIXTURE QUI RENVOIE UNE FONCTION ("factory") : chaque test peut créer autant d'utilisateurs
# qu'il veut, avec les paramètres qu'il veut : make_user("a@test.com", role=Role.MANAGER).
@pytest.fixture
def make_user(db: Session) -> Callable[..., User]:
    # Les paramètres après "*" doivent obligatoirement être nommés à l'appel (role=..., balance=...).
    def _make_user(
        email: str, *, role: Role = Role.EMPLOYEE, manager: User | None = None, balance: int = 25
    ) -> User:
        user = User(
            email=email,
            full_name=email.split("@")[0].capitalize(),
            hashed_password=hash_password("password123"),
            role=role,
            # Ternaire : l'id du manager s'il y en a un, sinon None.
            manager_id=manager.id if manager else None,
            leave_balance=balance,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    return _make_user


# Organisation de test : un RH, un manager, un employé de son équipe, et un employé sans manager.
@pytest.fixture
def hr(make_user) -> User:
    return make_user("rh@test.com", role=Role.HR)


@pytest.fixture
def manager(make_user) -> User:
    return make_user("manager@test.com", role=Role.MANAGER)


@pytest.fixture
def employee(make_user, manager: User) -> User:
    # Cet employé fait partie de l'équipe du manager.
    return make_user("employe@test.com", manager=manager)


@pytest.fixture
def outsider(make_user) -> User:
    # Employé qui n'est PAS dans l'équipe du manager.
    return make_user("externe@test.com")


# Fonction utilitaire : en-têtes HTTP d'un utilisateur authentifié.
def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


# Le lundi de la semaine prochaine : une date toujours dans le futur ET toujours un lundi,
# quel que soit le jour où l'on lance les tests (les tests ne dépendent donc pas de la date).
@pytest.fixture
def next_monday() -> date:
    today = date.today()
    # (7 - weekday) jours plus tard = le prochain lundi (weekday : lundi = 0).
    return today + timedelta(days=7 - today.weekday())
