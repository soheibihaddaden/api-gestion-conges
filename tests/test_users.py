# Tests de la gestion des comptes (réservée aux RH).

from fastapi.testclient import TestClient

from app.models import User
from tests.conftest import auth


def test_hr_creates_employee_with_default_balance(client: TestClient, hr: User, manager: User):
    payload = {
        "email": "nouveau@test.com",
        "password": "password123",
        "full_name": "Nouvel Employé",
        "manager_id": manager.id,
    }
    response = client.post("/users", json=payload, headers=auth(hr))
    assert response.status_code == 201
    data = response.json()
    # Rôle par défaut et solde par défaut (DEFAULT_LEAVE_BALANCE = 25).
    assert data["role"] == "employee"
    assert data["leave_balance"] == 25
    assert data["manager_id"] == manager.id


def test_employee_cannot_manage_users(client: TestClient, employee: User):
    # require_roles(Role.HR) bloque tout autre rôle avec un 403.
    assert client.get("/users", headers=auth(employee)).status_code == 403


def test_manager_cannot_manage_users(client: TestClient, manager: User):
    assert client.get("/users", headers=auth(manager)).status_code == 403


def test_duplicate_email_returns_409(client: TestClient, hr: User, employee: User):
    payload = {"email": "employe@test.com", "password": "password123", "full_name": "Doublon"}
    assert client.post("/users", json=payload, headers=auth(hr)).status_code == 409


def test_manager_id_must_point_to_a_manager(client: TestClient, hr: User, outsider: User):
    # outsider est un simple employé : il ne peut pas être manager.
    payload = {
        "email": "x@test.com",
        "password": "password123",
        "full_name": "X",
        "manager_id": outsider.id,
    }
    assert client.post("/users", json=payload, headers=auth(hr)).status_code == 400


def test_user_cannot_be_own_manager(client: TestClient, hr: User, manager: User):
    response = client.patch(
        f"/users/{manager.id}", json={"manager_id": manager.id}, headers=auth(hr)
    )
    assert response.status_code == 400


def test_hr_adjusts_balance_and_filters_by_role(
    client: TestClient, hr: User, manager: User, employee: User
):
    # Ajustement du solde d'un employé.
    response = client.patch(
        f"/users/{employee.id}", json={"leave_balance": 30}, headers=auth(hr)
    )
    assert response.status_code == 200
    assert response.json()["leave_balance"] == 30
    # Filtre par rôle : seulement le manager.
    managers = client.get("/users", params={"role": "manager"}, headers=auth(hr)).json()
    assert [u["email"] for u in managers] == ["manager@test.com"]
