"""Typed Pydantic workflow state for LangGraph orchestration."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class WorkflowState(BaseModel):
    workflow_id: str
    organization_id: str
    user_id: str
    objective: str
    scenario_key: str = "general_operations"
    mode: str = "demo"
    execution_plan: dict[str, Any] = Field(default_factory=dict)
    task_registry: dict[str, dict[str, Any]] = Field(default_factory=dict)
    agent_outputs: dict[str, dict[str, Any]] = Field(default_factory=dict)
    tool_history: list[dict[str, Any]] = Field(default_factory=list)
    pending_approvals: list[str] = Field(default_factory=list)
    retry_counters: dict[str, int] = Field(default_factory=dict)
    shared_context: dict[str, Any] = Field(default_factory=dict)
    workflow_status: str = "PENDING"
    errors: list[str] = Field(default_factory=list)
    final_result: dict[str, Any] = Field(default_factory=dict)

    # Guardrail limits
    iteration_count: int = 0
    model_call_count: int = 0
    max_retries: int = 2
    max_iterations: int = 24
    max_duration_seconds: int = 300
    max_model_calls: int = 40
    started_epoch: float = 0.0
    total_tokens_in: int = 0
    total_tokens_out: int = 0
    total_inference_ms: float = 0.0
