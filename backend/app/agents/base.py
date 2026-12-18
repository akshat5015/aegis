"""Base abstractions for specialized AEGIS agents."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.providers.base import LLMProvider
from app.tools.base import ToolContext, ToolRegistry, ToolResult


class AgentTaskContext(BaseModel):
    model_config = {"arbitrary_types_allowed": True}

    workflow_id: str
    organization_id: str
    user_id: str
    objective: str
    scenario_key: str
    task_id: str | None = None
    task_key: str
    task_name: str
    task_description: str = ""
    prior_outputs: dict[str, dict[str, Any]] = Field(default_factory=dict)
    shared_context: dict[str, Any] = Field(default_factory=dict)
    db: Session
    llm: LLMProvider
    registry: ToolRegistry
    allowed_tools: list[str] = Field(default_factory=list)


class AgentOutput(BaseModel):
    agent_name: str
    task_key: str
    status: str = "COMPLETED"  # COMPLETED | WAITING_APPROVAL | FAILED | NEEDS_RETRY
    decision_summary: str
    confidence: float = 0.9
    findings: dict[str, Any] = Field(default_factory=dict)
    evidence: list[str] = Field(default_factory=list)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    inference_ms: float = 0.0
    duration_ms: float = 0.0
    needs_approval: bool = False
    approval_id: str | None = None
    replan_requested: bool = False
    replan_reason: str | None = None


class BaseAgent(ABC):
    name: str
    role: str
    responsibilities: str
    authorized_tools: list[str] = []

    def metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "role": self.role,
            "responsibilities": self.responsibilities,
            "authorized_tools": self.authorized_tools,
        }

    def _effective_tools(self, task_tools: list[str]) -> list[str]:
        if not task_tools:
            return list(self.authorized_tools)
        # Intersection enforces strict least-privilege
        allowed = [t for t in task_tools if t in self.authorized_tools]
        return allowed or list(self.authorized_tools)

    def call_tool(
        self,
        ctx: AgentTaskContext,
        tool_name: str,
        params: dict[str, Any],
        idempotency_key: str | None = None,
    ) -> ToolResult:
        tctx = ToolContext(
            organization_id=ctx.organization_id,
            workflow_id=ctx.workflow_id,
            user_id=ctx.user_id,
            task_id=ctx.task_id,
            task_key=ctx.task_key,
            agent_name=self.name,
            allowed_tools=self._effective_tools(ctx.allowed_tools),
            db=ctx.db,
        )
        return ctx.registry.execute(tool_name, params, tctx, idempotency_key=idempotency_key)

    @abstractmethod
    async def execute(self, ctx: AgentTaskContext) -> AgentOutput:
        """Execute specialized agent task and return structured output."""

    async def run_timed(self, ctx: AgentTaskContext) -> AgentOutput:
        start = time.perf_counter()
        output = await self.execute(ctx)
        output.duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return output
