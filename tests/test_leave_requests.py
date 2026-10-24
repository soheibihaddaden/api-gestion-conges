# Tests du cycle de vie des demandes de congés : création, validation, refus, annulation, visibilité.

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import User
from tests.conftest import auth


# Fonction utilitaire : pose une demande pour "user" et renvoie la réponse HTTP.
# .isoformat() transforme une date en texte "AAAA-MM-JJ", le format attendu en JSON.
def request_leave(client: TestClient, user: User, start: date, end: date):
    return client.post(
        "/leave-requests",
        json={"start_date": start.isoformat(), "end_date": end.isoformat(), "reason": "Vacances"},
        headers=auth(user),
    )


def test_create_request_counts_business_days(
    client: TestClient, employee: User, next_monday: date
):
    # Du lundi au dimanche : 5 jours ouvrés seulement.
    response = request_leave(client, employee, next_monday, next_monday + timedelta(days=6))
    assert response.status_code == 201
    assert response.json()["days"] == 5
    assert response.json()["status"] == "pending"


def test_end_before_start_returns_422(client: TestClient, employee: User, next_monday: date):
    # Refusé par le model_validator du schéma.
    response = request_leave(client, employee, next_monday, next_monday - timedelta(days=1))
    assert response.status_code == 422


def test_request_in_the_past_returns_400(client: TestClient, employee: User):
    yesterday = date.today() - timedelta(days=1)
    assert request_leave(client, employee, yesterday, yesterday).status_code == 400


def test_weekend_only_returns_400(client: TestClient, employee: User, next_monday: date):
    saturday = next_monday + timedelta(days=5)
    response = request_leave(client, employee, saturday, saturday + timedelta(days=1))
    assert response.status_code == 400


def test_overlapping_request_returns_409(client: TestClient, employee: User, next_monday: date):
    request_leave(client, employee, next_monday, next_monday + timedelta(days=4))
    # Le mercredi est déjà couvert par la première demande.
    wednesday = next_monday + timedelta(days=2)
    assert request_leave(client, employee, wednesday, wednesday).status_code == 409


def test_pending_days_reduce_available_balance(
    client: TestClient, make_user, manager: User, next_monday: date
):
    # Solde de 7 jours : une 1re demande de 5 jours, puis une 2e de 5 jours => refusée (7 - 5 = 2).
    worker = make_user("solde@test.com", manager=manager, balance=7)
    first = request_leave(client, worker, next_monday, next_monday + timedelta(days=4))
    assert first.status_code == 201
    week_after = next_monday + timedelta(days=7)
    second = request_leave(client, worker, week_after, week_after + timedelta(days=4))
    assert second.status_code == 400
    assert "Solde insuffisant" in second.json()["detail"]


def test_manager_approves_team_request(
    client: TestClient, db: Session, employee: User, manager: User, next_monday: date
):
    leave_id = request_leave(client, employee, next_monday, next_monday + timedelta(days=4)).json()["id"]
    response = client.post(
        f"/leave-requests/{leave_id}/approve",
        json={"comment": "Bonnes vacances"},
        headers=auth(manager),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert response.json()["reviewer_id"] == manager.id
    # Le solde a été décompté : 25 - 5 = 20.
    db.refresh(employee)
    assert employee.leave_balance == 20


def test_manager_cannot_approve_outside_team(
    client: TestClient, outsider: User, manager: User, next_monday: date
):
    leave_id = request_leave(client, outsider, next_monday, next_monday).json()["id"]
    response = client.post(f"/leave-requests/{leave_id}/approve", headers=auth(manager))
    assert response.status_code == 403


def test_nobody_approves_own_request(
    client: TestClient, hr: User, next_monday: date
):
    # Même les RH ne valident pas leur propre demande.
    leave_id = request_leave(client, hr, next_monday, next_monday).json()["id"]
    assert client.post(f"/leave-requests/{leave_id}/approve", headers=auth(hr)).status_code == 403


def test_hr_can_approve_anyone(client: TestClient, outsider: User, hr: User, next_monday: date):
    leave_id = request_leave(client, outsider, next_monday, next_monday).json()["id"]
    assert client.post(f"/leave-requests/{leave_id}/approve", headers=auth(hr)).status_code == 200


def test_cannot_decide_twice(client: TestClient, employee: User, manager: User, next_monday: date):
    leave_id = request_leave(client, employee, next_monday, next_monday).json()["id"]
    client.post(f"/leave-requests/{leave_id}/approve", headers=auth(manager))
    # La demande n'est plus en attente => 409.
    response = client.post(f"/leave-requests/{leave_id}/reject", headers=auth(manager))
    assert response.status_code == 409


def test_reject_keeps_balance(
    client: TestClient, db: Session, employee: User, manager: User, next_monday: date
):
    leave_id = request_leave(client, employee, next_monday, next_monday + timedelta(days=4)).json()["id"]
    response = client.post(
        f"/leave-requests/{leave_id}/reject",
        json={"comment": "Période chargée"},
        headers=auth(manager),
    )
    assert response.json()["status"] == "rejected"
    assert response.json()["review_comment"] == "Période chargée"
    db.refresh(employee)
    assert employee.leave_balance == 25


def test_cancel_approved_future_request_refunds_days(
    client: TestClient, db: Session, employee: User, manager: User, next_monday: date
):
    leave_id = request_leave(client, employee, next_monday, next_monday + timedelta(days=4)).json()["id"]
    client.post(f"/leave-requests/{leave_id}/approve", headers=auth(manager))
    response = client.post(f"/leave-requests/{leave_id}/cancel", headers=auth(employee))
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    # Les 5 jours décomptés à la validation ont été rendus.
    db.refresh(employee)
    assert employee.leave_balance == 25


def test_only_owner_can_cancel(client: TestClient, employee: User, manager: User, next_monday: date):
    leave_id = request_leave(client, employee, next_monday, next_monday).json()["id"]
    assert client.post(f"/leave-requests/{leave_id}/cancel", headers=auth(manager)).status_code == 403


def test_list_depends_on_role(
    client: TestClient, employee: User, outsider: User, manager: User, hr: User, next_monday: date
):
    request_leave(client, employee, next_monday, next_monday)
    request_leave(client, outsider, next_monday, next_monday)

    # Fonction locale : les ids des employés dont "user" peut voir les demandes.
    def visible_employees(user: User) -> set[int]:
        items = client.get("/leave-requests", headers=auth(user)).json()
        # Compréhension d'ensemble : {…} crée un set (pas de doublons, ordre indifférent).
        return {item["employee_id"] for item in items}

    # L'employé ne voit que lui-même, le manager voit son équipe, les RH voient tout.
    assert visible_employees(employee) == {employee.id}
    assert visible_employees(manager) == {employee.id}
    assert visible_employees(hr) == {employee.id, outsider.id}


def test_filter_by_status(client: TestClient, employee: User, manager: User, next_monday: date):
    first = request_leave(client, employee, next_monday, next_monday).json()["id"]
    request_leave(client, employee, next_monday + timedelta(days=1), next_monday + timedelta(days=1))
    client.post(f"/leave-requests/{first}/approve", headers=auth(manager))
    # ?status=approved : grâce à alias="status" dans la route.
    approved = client.get(
        "/leave-requests", params={"status": "approved"}, headers=auth(employee)
    ).json()
    assert [item["id"] for item in approved] == [first]


def test_outsider_cannot_read_other_request(
    client: TestClient, employee: User, outsider: User, next_monday: date
):
    leave_id = request_leave(client, employee, next_monday, next_monday).json()["id"]
    assert client.get(f"/leave-requests/{leave_id}", headers=auth(outsider)).status_code == 403
