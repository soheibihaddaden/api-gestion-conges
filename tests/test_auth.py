# Tests de l'authentification.

from fastapi.testclient import TestClient

from app.models import User
from tests.conftest import auth


def test_login_then_me(client: TestClient, employee: User):
    # Connexion par formulaire (data=...), comme l'exige OAuth2. Mot de passe défini dans make_user.
    response = client.post(
        "/auth/login", data={"username": "employe@test.com", "password": "password123"}
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    # Le profil contient le rôle et le solde de congés.
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["role"] == "employee"
    assert me.json()["leave_balance"] == 25


def test_login_wrong_password_returns_401(client: TestClient, employee: User):
    response = client.post(
        "/auth/login", data={"username": "employe@test.com", "password": "mauvais"}
    )
    assert response.status_code == 401


def test_me_without_token_returns_401(client: TestClient):
    assert client.get("/auth/me").status_code == 401


def test_inactive_user_is_rejected(client: TestClient, db, employee: User):
    # Un compte désactivé ne peut plus utiliser son token.
    employee.is_active = False
    db.commit()
    assert client.get("/auth/me", headers=auth(employee)).status_code == 401
