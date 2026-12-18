"""Authentication, RBAC, and authorization enforcement tests."""

from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["mode"] == "demo"
    assert data["database"]["status"] == "ok"


def test_protected_endpoint_requires_auth(client: TestClient):
    assert client.get("/api/v1/dashboard/overview").status_code == 401
    assert client.get("/api/v1/workflows").status_code == 401
    assert client.get("/api/v1/approvals").status_code == 401


def test_invalid_login_rejected(client: TestClient):
    resp = client.post("/api/v1/auth/login", json={"email": "admin@aegis.local", "password": "wrong"})
    assert resp.status_code == 401


def test_register_defaults_to_analyst_role(client: TestClient):
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": "newbie@aegis.local", "full_name": "New User", "password": "StrongPassword!9"},
    )
    assert resp.status_code == 201
    assert resp.json()["user"]["role"] == "ANALYST"


def test_analyst_cannot_decide_approval(client: TestClient, analyst_headers: dict[str, str]):
    # Start a workflow that creates a pending approval
    wf_resp = client.post(
        "/api/v1/workflows",
        json={"objective": "Investigate why operational expenses increased this month", "run_sync": True},
        headers=analyst_headers,
    )
    assert wf_resp.status_code == 200 or wf_resp.status_code == 201
    wf_id = wf_resp.json()["id"]
    detail = client.get(f"/api/v1/workflows/{wf_id}", headers=analyst_headers).json()
    assert detail["workflow"]["status"] == "WAITING_APPROVAL"
    approval_id = detail["approvals"][0]["id"]

    # ANALYST attempting to approve must receive 403 Forbidden
    deny = client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "APPROVE", "notes": "unauthorized attempt"},
        headers=analyst_headers,
    )
    assert deny.status_code == 403
