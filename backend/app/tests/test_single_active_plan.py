import pytest
from fastapi.testclient import TestClient

PLAN_KINDS = ["training-plans", "diet-plans"]


def _client_id(api: TestClient, name: str = "Cliente Planes") -> str:
    return api.post("/api/clients", json={"full_name": name}).json()["id"]


def _create_plan(
    api: TestClient, kind: str, client_id: str, title: str, plan_status: str
) -> str:
    response = api.post(
        f"/api/clients/{client_id}/{kind}",
        json={"title": title, "status": plan_status},
    )
    assert response.status_code == 201
    return response.json()["id"]


def _statuses(api: TestClient, kind: str, client_id: str) -> dict[str, str]:
    plans = api.get(f"/api/clients/{client_id}/{kind}").json()
    return {plan["title"]: plan["status"] for plan in plans}


@pytest.mark.parametrize("kind", PLAN_KINDS)
def test_creating_an_active_plan_archives_the_previous_one(
    authenticated_client: TestClient, kind: str
) -> None:
    client_id = _client_id(authenticated_client)
    _create_plan(authenticated_client, kind, client_id, "Vieja", "active")
    _create_plan(authenticated_client, kind, client_id, "Nueva", "active")

    assert _statuses(authenticated_client, kind, client_id) == {
        "Vieja": "archived",
        "Nueva": "active",
    }


@pytest.mark.parametrize("kind", PLAN_KINDS)
def test_activating_a_draft_archives_the_active_one_only(
    authenticated_client: TestClient, kind: str
) -> None:
    client_id = _client_id(authenticated_client)
    _create_plan(authenticated_client, kind, client_id, "En curso", "active")
    draft_id = _create_plan(authenticated_client, kind, client_id, "Nueva", "draft")
    _create_plan(authenticated_client, kind, client_id, "Otra", "draft")

    response = authenticated_client.patch(
        f"/api/{kind}/{draft_id}", json={"status": "active"}
    )

    assert response.status_code == 200
    assert _statuses(authenticated_client, kind, client_id) == {
        "En curso": "archived",
        "Nueva": "active",
        "Otra": "draft",
    }


@pytest.mark.parametrize("kind", PLAN_KINDS)
def test_activating_leaves_other_clients_and_the_other_kind_alone(
    authenticated_client: TestClient, kind: str
) -> None:
    other_kind = next(candidate for candidate in PLAN_KINDS if candidate != kind)
    mine = _client_id(authenticated_client, "Propio")
    theirs = _client_id(authenticated_client, "Ajeno")
    _create_plan(authenticated_client, kind, theirs, "Ajena", "active")
    _create_plan(authenticated_client, other_kind, mine, "Otro tipo", "active")

    _create_plan(authenticated_client, kind, mine, "Mía", "active")

    assert _statuses(authenticated_client, kind, theirs) == {"Ajena": "active"}
    assert _statuses(authenticated_client, other_kind, mine) == {"Otro tipo": "active"}
