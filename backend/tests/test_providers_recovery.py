"""Tests for LLM provider abstraction, structured JSON parsing, cancellation, and checkpoint recovery."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.database.session import SessionLocal
from app.models.entities import WorkflowStatus
from app.orchestration.checkpointer import load_latest_checkpoint
from app.providers.base import extract_json_object
from app.providers.compatible_local import CompatibleLocalProvider
from app.providers.demo_provider import DemoProvider
from app.providers.factory import build_llm_provider
from app.providers.ollama import OllamaProvider
from app.providers.transformers_provider import TransformersProvider


def test_provider_factory_selects_expected_backends():
    assert isinstance(build_llm_provider(Settings(aegis_mode="demo")), DemoProvider)
    assert isinstance(build_llm_provider(Settings(aegis_mode="local", llm_provider="ollama")), OllamaProvider)
    assert isinstance(build_llm_provider(Settings(aegis_mode="local", llm_provider="transformers")), TransformersProvider)
    assert isinstance(
        build_llm_provider(Settings(aegis_mode="local", llm_provider="compatible_local")),
        CompatibleLocalProvider,
    )


def test_extract_json_object_variants():
    assert extract_json_object('{"a": 1}') == {"a": 1}
    assert extract_json_object('Sure!\n```json\n{"x": "ok", "n": 2}\n```') == {"x": "ok", "n": 2}
    assert extract_json_object('Output: {"nested": {"k": true}} done.') == {"nested": {"k": True}}
    with pytest.raises(ValueError):
        extract_json_object("no json here")


async def test_ollama_provider_health_check_graceful_when_offline():
    prov = OllamaProvider(base_url="http://127.0.0.1:19999", model="qwen2.5:7b-instruct")
    status = await prov.health_check()
    assert status["provider"] == "ollama"
    assert status["status"] == "unavailable"
    assert "hint" in status


def test_checkpoint_persistence_and_workflow_cancel(client: TestClient, manager_headers: dict[str, str]):
    resp = client.post(
        "/api/v1/workflows",
        json={"objective": "Investigate why operational expenses increased this month", "run_sync": True},
        headers=manager_headers,
    )
    wf_id = resp.json()["id"]
    with SessionLocal() as db:
        loaded = load_latest_checkpoint(db, wf_id)
        assert loaded is not None
        state, node_name, ver = loaded
        assert node_name == "approval_gate_node"
        assert state.workflow_status == WorkflowStatus.WAITING_APPROVAL.value
        assert ver >= 2

    cancel_resp = client.post(f"/api/v1/workflows/{wf_id}/cancel", headers=manager_headers)
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"
