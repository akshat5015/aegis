"""Tests for Knowledge Base RAG, Dashboard analytics, Agent Observatory, and 32 Evaluations."""

from fastapi.testclient import TestClient


def test_knowledge_upload_and_search(client: TestClient, admin_headers: dict[str, str]):
    content = b"# Travel Policy\nDomestic flight cap is $650. International travel requires VP approval."
    upload = client.post(
        "/api/v1/knowledge/upload",
        files={"file": ("travel_policy.md", content, "text/markdown")},
        data={"title": "Corporate Travel Policy", "doc_type": "POLICY"},
        headers=admin_headers,
    )
    assert upload.status_code == 201
    doc = upload.json()
    assert doc["chunk_count"] >= 1
    assert doc["status"] == "INDEXED"

    search = client.post(
        "/api/v1/knowledge/search",
        json={"query": "domestic flight cap VP approval", "top_k": 3},
        headers=admin_headers,
    )
    assert search.status_code == 200
    chunks = search.json()["chunks"]
    assert any("Travel Policy" in c["title"] for c in chunks)
    assert all(c["trust_level"] == "UNTRUSTED_ENTERPRISE_DATA" for c in chunks)


def test_run_32_deterministic_evaluations(client: TestClient, admin_headers: dict[str, str]):
    resp = client.post("/api/v1/evaluations/run", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_scenarios"] >= 30
    assert data["passed_scenarios"] == data["total_scenarios"], [
        r for r in data["results"] if not r["passed"]
    ]
    assert data["task_completion_rate"] == 100.0


def test_dashboard_and_agents_endpoints(client: TestClient, admin_headers: dict[str, str]):
    dash = client.get("/api/v1/dashboard/overview", headers=admin_headers)
    assert dash.status_code == 200
    body = dash.json()
    assert "total_workflows" in body
    assert "agent_utilization" in body
    assert len(body["agent_utilization"]) == 7

    agents = client.get("/api/v1/agents", headers=admin_headers)
    assert agents.status_code == 200
    assert len(agents.json()["agents"]) == 7
    assert len(agents.json()["tools"]) == 18
