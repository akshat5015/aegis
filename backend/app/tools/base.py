"""Central controlled Tool Execution Framework.

Every tool has:
- Pydantic v2 input validation
- Structured output envelope
- Agent allowlist / permission enforcement
- Execution duration tracking
- Persistent tool_executions audit trail
- Optional idempotency keys for mutating operations
- NO arbitrary Python, SQL, or shell execution
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, Callable

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.models.entities import ToolExecution
from app.observability.events import emit_event, record_audit_log
from app.security.redaction import redact_data


class ToolContext(BaseModel):
    model_config = {"arbitrary_types_allowed": True}

    organization_id: str
    workflow_id: str
    user_id: str
    task_id: str | None = None
    task_key: str | None = None
    agent_name: str
    allowed_tools: list[str] = Field(default_factory=list)
    db: Session


class ToolResult(BaseModel):
    tool_name: str
    status: str  # SUCCESS | FAILED | DENIED
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    duration_ms: float = 0.0
    idempotent_replay: bool = False


class BaseTool(ABC):
    name: str
    description: str
    category: str
    is_mutating: bool = False
    requires_approval: bool = False
    input_schema: type[BaseModel]

    @abstractmethod
    def run(self, params: BaseModel, ctx: ToolContext) -> dict[str, Any]:
        """Execute validated tool logic and return structured dict."""

    def metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "is_mutating": self.is_mutating,
            "requires_approval": self.requires_approval,
            "input_schema": self.input_schema.model_json_schema(),
        }


class ToolRegistry:
    """Central registry enforcing schema validation, permissions, idempotency, and logging."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def list_tools(self) -> list[dict[str, Any]]:
        return [t.metadata() for t in self._tools.values()]

    def list_names(self) -> list[str]:
        return sorted(self._tools.keys())

    def execute(
        self,
        name: str,
        raw_input: dict[str, Any],
        ctx: ToolContext,
        idempotency_key: str | None = None,
    ) -> ToolResult:
        start = time.perf_counter()
        tool = self._tools.get(name)
        if tool is None:
            return self._record(
                ctx=ctx,
                tool_name=name,
                input_data=raw_input,
                output_data={},
                status="FAILED",
                error=f"Unknown tool '{name}'.",
                duration_ms=(time.perf_counter() - start) * 1000.0,
                idempotency_key=idempotency_key,
            )

        # Permission check against task/agent allowlist
        if ctx.allowed_tools and name not in ctx.allowed_tools:
            return self._record(
                ctx=ctx,
                tool_name=name,
                input_data=raw_input,
                output_data={},
                status="DENIED",
                error=f"Agent '{ctx.agent_name}' is not permitted to invoke tool '{name}'.",
                duration_ms=(time.perf_counter() - start) * 1000.0,
                idempotency_key=idempotency_key,
            )

        # Idempotency check for mutating tools
        if tool.is_mutating and idempotency_key:
            prior = (
                ctx.db.query(ToolExecution)
                .filter(
                    ToolExecution.idempotency_key == idempotency_key,
                    ToolExecution.tool_name == name,
                    ToolExecution.status == "SUCCESS",
                )
                .first()
            )
            if prior:
                return ToolResult(
                    tool_name=name,
                    status="SUCCESS",
                    data=prior.output_json,
                    duration_ms=0.0,
                    idempotent_replay=True,
                )

        # Strict Pydantic input validation
        try:
            validated = tool.input_schema.model_validate(raw_input)
        except ValidationError as exc:
            return self._record(
                ctx=ctx,
                tool_name=name,
                input_data=raw_input,
                output_data={},
                status="FAILED",
                error=f"Input validation failed: {exc.errors()}",
                duration_ms=(time.perf_counter() - start) * 1000.0,
                idempotency_key=idempotency_key,
            )

        emit_event(
            ctx.db,
            workflow_id=ctx.workflow_id,
            event_type="tool_invoked",
            agent_name=ctx.agent_name,
            task_key=ctx.task_key,
            message=f"{ctx.agent_name} invoked tool '{name}'.",
            payload={"tool_name": name, "input": redact_data(raw_input)},
        )

        try:
            output = tool.run(validated, ctx)
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return self._record(
                ctx=ctx,
                tool_name=name,
                input_data=validated.model_dump(mode="json"),
                output_data=output,
                status="SUCCESS",
                error=None,
                duration_ms=duration_ms,
                idempotency_key=idempotency_key,
            )
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return self._record(
                ctx=ctx,
                tool_name=name,
                input_data=validated.model_dump(mode="json"),
                output_data={},
                status="FAILED",
                error=str(exc),
                duration_ms=duration_ms,
                idempotency_key=idempotency_key,
            )

    def _record(
        self,
        *,
        ctx: ToolContext,
        tool_name: str,
        input_data: dict[str, Any],
        output_data: dict[str, Any],
        status: str,
        error: str | None,
        duration_ms: float,
        idempotency_key: str | None,
    ) -> ToolResult:
        safe_in = redact_data(input_data)
        safe_out = redact_data(output_data)
        rec = ToolExecution(
            workflow_id=ctx.workflow_id,
            task_id=ctx.task_id,
            agent_name=ctx.agent_name,
            tool_name=tool_name,
            idempotency_key=idempotency_key,
            input_json=safe_in,
            output_json=safe_out,
            status=status,
            error_message=error,
            duration_ms=duration_ms,
        )
        ctx.db.add(rec)
        ctx.db.commit()

        record_audit_log(
            ctx.db,
            action=f"TOOL_{status}",
            entity_type="tool_execution",
            entity_id=rec.id,
            organization_id=ctx.organization_id,
            workflow_id=ctx.workflow_id,
            actor_user_id=ctx.user_id,
            actor_agent=ctx.agent_name,
            details={"tool_name": tool_name, "duration_ms": duration_ms, "error": error},
        )

        emit_event(
            ctx.db,
            workflow_id=ctx.workflow_id,
            event_type="tool_completed",
            agent_name=ctx.agent_name,
            task_key=ctx.task_key,
            message=(
                f"Tool '{tool_name}' {status.lower()} in {duration_ms:.1f} ms."
                if not error
                else f"Tool '{tool_name}' {status.lower()}: {error}"
            ),
            payload={"tool_name": tool_name, "status": status, "duration_ms": duration_ms},
        )

        return ToolResult(
            tool_name=tool_name,
            status=status,
            data=output_data,
            error=error,
            duration_ms=duration_ms,
        )


def mcp_tool_manifest(registry: ToolRegistry) -> list[dict[str, Any]]:
    """Optional MCP-compatible tool descriptor export (core platform has no MCP dependency)."""
    return [
        {
            "name": meta["name"],
            "description": meta["description"],
            "inputSchema": meta["input_schema"],
        }
        for meta in registry.list_tools()
    ]
