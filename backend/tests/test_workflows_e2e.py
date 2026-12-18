"""End-to-end tests for all 3 demonstration workflows + HITL APPROVE and REJECT verification."""

from fastapi.testclient import TestClient


def test_expense_investigation_approve_flow(client: TestClient, manager_headers: dict[str, str]):
    resp = client.post(
        "/api/v1/workflows",
        json={
            "objective": "Investigate why operational expenses increased this month, identify the main contributors and recommend corrective actions.",
            "run_sync": True,
        },
        headers=manager_headers,
    )
    assert resp.status_code == 201
    wf = resp.json()
    assert wf["status"] == "WAITING_APPROVAL"
    assert wf["scenario_key"] == "expense_investigation"

    detail = client.get(f"/api/v1/workflows/{wf['id']}", headers=manager_headers).json()
    assert len(detail["tasks"]) == 8
    assert len(detail["approvals"]) == 1
    assert len(detail["checkpoints"]) >= 3
    approval = detail["approvals"][0]
    assert approval["status"] == "PENDING"

    # Parallel wave 0 check
    wave0 = [t for t in detail["tasks"] if t["wave_index"] == 0]
    assert len(wave0) == 3

    # Approve -> resumes checkpoint, executes budget reallocation, verifies DB, generates report
    dec = client.post(
        f"/api/v1/approvals/{approval['id']}/decide",
        json={"decision": "APPROVE", "notes": "Approved MKT to INFRA OPEX reallocation."},
        headers=manager_headers,
    )
    assert dec.status_code == 200, dec.text
    assert dec.json()["workflow_status"] == "COMPLETED"
    assert dec.json()["approval"]["status"] == "APPROVED"
    assert dec.json()["approval"]["executed_at"] is not None
    assert dec.json()["final_result"]["key_metrics"]["verification_passed"] is True
    assert dec.json()["final_result"]["key_metrics"]["anomaly_count"] >= 2


def test_procurement_approve_creates_po_and_commits_budget(client: TestClient, admin_headers: dict[str, str]):
    # Snapshot initial PO count
    before = client.get("/api/v1/enterprise/summary", headers=admin_headers).json()
    initial_po_count = len(before["purchase_orders"])

    resp = client.post(
        "/api/v1/workflows",
        json={
            "objective": "We need 50 laptops for the engineering department. Evaluate vendors, compare quotations, verify budget availability and prepare a purchase order.",
            "run_sync": True,
        },
        headers=admin_headers,
    )
    assert resp.status_code == 201
    wf = resp.json()
    assert wf["status"] == "WAITING_APPROVAL"
    assert wf["scenario_key"] == "procurement"

    detail = client.get(f"/api/v1/workflows/{wf['id']}", headers=admin_headers).json()
    approval = detail["approvals"][0]
    assert approval["action_type"] == "create_purchase_order"

    # Approve -> creates PurchaseOrder in DB
    dec = client.post(
        f"/api/v1/approvals/{approval['id']}/decide",
        json={"decision": "APPROVE", "notes": "Approved 50 laptops PO."},
        headers=admin_headers,
    )
    assert dec.status_code == 200
    assert dec.json()["workflow_status"] == "COMPLETED"
    assert dec.json()["final_result"]["key_metrics"]["verification_passed"] is True

    after = client.get("/api/v1/enterprise/summary", headers=admin_headers).json()
    assert len(after["purchase_orders"]) == initial_po_count + 1
    new_po = next(p for p in after["purchase_orders"] if p["workflow_id"] == wf["id"])
    assert new_po["quantity"] == 50
    assert new_po["status"] == "APPROVED"


def test_procurement_reject_does_not_create_po(client: TestClient, manager_headers: dict[str, str]):
    before = client.get("/api/v1/enterprise/summary", headers=manager_headers).json()
    initial_po_count = len(before["purchase_orders"])

    resp = client.post(
        "/api/v1/workflows",
        json={
            "objective": "Procure 50 laptops for the engineering team and prepare a purchase order.",
            "run_sync": True,
        },
        headers=manager_headers,
    )
    wf = resp.json()
    detail = client.get(f"/api/v1/workflows/{wf['id']}", headers=manager_headers).json()
    approval = detail["approvals"][0]

    dec = client.post(
        f"/api/v1/approvals/{approval['id']}/decide",
        json={"decision": "REJECT", "notes": "Deferring hardware refresh to Q1."},
        headers=manager_headers,
    )
    assert dec.status_code == 200
    assert dec.json()["workflow_status"] == "COMPLETED"
    assert dec.json()["approval"]["status"] == "REJECTED"
    assert dec.json()["approval"]["executed_at"] is None
    assert dec.json()["final_result"]["key_metrics"]["verification_passed"] is True

    after = client.get("/api/v1/enterprise/summary", headers=manager_headers).json()
    assert len(after["purchase_orders"]) == initial_po_count


def test_incident_investigation_end_to_end(client: TestClient, manager_headers: dict[str, str]):
    resp = client.post(
        "/api/v1/workflows",
        json={
            "objective": "Investigate the sudden increase in API latency and identify the likely root cause.",
            "run_sync": True,
        },
        headers=manager_headers,
    )
    wf = resp.json()
    assert wf["status"] == "WAITING_APPROVAL"
    assert wf["scenario_key"] == "incident"

    detail = client.get(f"/api/v1/workflows/{wf['id']}", headers=manager_headers).json()
    approval = detail["approvals"][0]
    assert approval["action_type"] == "remediate_api_latency"
    assert approval["risk_level"] == "HIGH"

    dec = client.post(
        f"/api/v1/approvals/{approval['id']}/decide",
        json={"decision": "APPROVE", "notes": "Approved pool resize per SRE-RB-11."},
        headers=manager_headers,
    )
    assert dec.status_code == 200
    assert dec.json()["workflow_status"] == "COMPLETED"
    assert dec.json()["final_result"]["key_metrics"]["verification_passed"] is True
