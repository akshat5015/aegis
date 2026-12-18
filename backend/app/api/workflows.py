"""Workflows API: create, execute, stream SSE events, inspect trace & graph, cancel."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.database.session import SessionLocal, get_db
from app.models.entities import (
    AgentExecution,
    ApprovalRequest,
    ToolExecution,
    User,
    Workflow,
    WorkflowEvent,
    WorkflowStatus,
    WorkflowTask,
)
from app.observability.events import broker, emit_event, format_sse, record_audit_log
from app.orchestration.checkpointer import list_checkpoints
from app.orchestration.runner import cancel_workflow, run_workflow_initial
from app.security.auth import assert_org_access, get_current_user

router = APIRouter(prefix="/workflows", tags=["Workflows"])

DEMO_SCENARIOS = [
    {
        "key": "expense_investigation",
        "title": "Expense Anomaly Investigation",
        "description": "Investigate why operational expenses spiked in 2026-12, attribute departmental anomalies, retrieve FIN-POL-04, and propose a budget reallocation.",
        "objective": "Investigate why operational expenses increased this month, identify the main contributors and recommend corrective actions.",
    },
    {
        "key": "procurement",
        "title": "Autonomous Procurement (50 Laptops)",
        "description": "Evaluate approved hardware vendors, compute bulk-discounted quotes, verify Engineering budget headroom, check PROC-POL-02, and prepare an approved PO.",
        "objective": "We need 50 laptops for the engineering department. Evaluate vendors, compare quotations, verify budget availability and prepare a purchase order.",
    },
    {
        "key": "incident",
        "title": "Operational Incident Investigation",
        "description": "Correlate API latency spike & HTTP 5xx errors with database connection pool saturation, consult SRE-RB-11, and execute approval-gated simulated remediation.",
        "objective": "Investigate the sudden increase in API latency and identify the likely root cause.",
    },
]


class CreateWorkflowRequest(BaseModel):
    objective: str = Field(..., min_length=8, max_length=2000)
    title: str | None = Field(default=None, max_length=200)
    scenario_key: str | None = Field(default=None)
    mode: str | None = Field(default=None, description="'demo' or 'local'; defaults to AEGIS_MODE")
    run_sync: bool = Field(default=False, description="Execute synchronously within request (useful for CLI/tests)")


def _serialize_workflow(wf: Workflow) -> dict[str, Any]:
    return {
        "id": wf.id,
        "title": wf.title,
        "objective": wf.objective,
        "scenario_key": wf.scenario_key,
        "mode": wf.mode,
        "provider_used": wf.provider_used,
        "model_used": wf.model_used,
        "status": wf.status,
        "iteration_count": wf.iteration_count,
        "retry_count": wf.retry_count,
        "model_call_count": wf.model_call_count,
        "total_tokens_in": wf.total_tokens_in,
        "total_tokens_out": wf.total_tokens_out,
        "total_inference_ms": wf.total_inference_ms,
        "duration_ms": wf.duration_ms,
        "error_message": wf.error_message,
        "execution_plan": wf.execution_plan_json,
        "final_result": wf.final_result_json,
        "started_at": wf.started_at.isoformat() if wf.started_at else None,
        "completed_at": wf.completed_at.isoformat() if wf.completed_at else None,
        "created_at": wf.created_at.isoformat(),
    }


def _run_wf_background(workflow_id: str) -> None:
    async def _go():
        with SessionLocal() as db:
            wf = db.get(Workflow, workflow_id)
            if wf:
                await run_workflow_initial(db, wf)

    asyncio.run(_go())


@router.get("/scenarios")
def list_demo_scenarios():
    return {"scenarios": DEMO_SCENARIOS}


@router.get("")
def list_workflows(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Workflow).filter(Workflow.organization_id == user.organization_id)
    if status:
        q = q.filter(Workflow.status == status.upper())
    rows = q.order_by(desc(Workflow.created_at)).limit(limit).all()
    return {"count": len(rows), "workflows": [_serialize_workflow(w) for w in rows]}


@router.post("", status_code=201)
async def create_workflow(
    payload: CreateWorkflowRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    mode = payload.mode if payload.mode in ("demo", "local") else settings.aegis_mode
    title = payload.title or (payload.objective[:72] + ("..." if len(payload.objective) > 72 else ""))
    wf = Workflow(
        organization_id=user.organization_id,
        user_id=user.id,
        title=title,
        objective=payload.objective.strip(),
        scenario_key=payload.scenario_key,
        mode=mode,
        provider_used="demo" if mode == "demo" else settings.llm_provider,
        model_used="deterministic-fixture" if mode == "demo" else settings.llm_model,
        status=WorkflowStatus.PENDING.value,
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)

    emit_event(
        db,
        workflow_id=wf.id,
        event_type="workflow_created",
        message=f"Workflow created in {mode.upper()} mode.",
        payload={"mode": mode, "scenario_key": payload.scenario_key},
    )
    record_audit_log(
        db,
        action="WORKFLOW_CREATED",
        entity_type="workflow",
        entity_id=wf.id,
        organization_id=user.organization_id,
        workflow_id=wf.id,
        actor_user_id=user.id,
        details={"mode": mode, "objective": wf.objective[:160]},
    )

    if payload.run_sync:
        await run_workflow_initial(db, wf)
        db.refresh(wf)
    else:
        background_tasks.add_task(_run_wf_background, wf.id)

    return _serialize_workflow(wf)


@router.get("/{workflow_id}")
def get_workflow_detail(
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wf = db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("Workflow not found.")
    assert_org_access(user, wf.organization_id)

    tasks = (
        db.query(WorkflowTask)
        .filter(WorkflowTask.workflow_id == wf.id)
        .order_by(WorkflowTask.wave_index.asc(), WorkflowTask.created_at.asc())
        .all()
    )
    agent_execs = (
        db.query(AgentExecution)
        .filter(AgentExecution.workflow_id == wf.id)
        .order_by(AgentExecution.started_at.asc())
        .all()
    )
    tool_execs = (
        db.query(ToolExecution)
        .filter(ToolExecution.workflow_id == wf.id)
        .order_by(ToolExecution.executed_at.asc())
        .all()
    )
    approvals = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.workflow_id == wf.id)
        .order_by(ApprovalRequest.created_at.desc())
        .all()
    )
    events = (
        db.query(WorkflowEvent)
        .filter(WorkflowEvent.workflow_id == wf.id)
        .order_by(WorkflowEvent.seq.asc())
        .all()
    )

    # Build React Flow graph payload derived from ACTUAL backend execution tasks
    nodes = [
        {
            "id": "plan",
            "type": "plan",
            "wave_index": -1,
            "data": {
                "task_key": "plan",
                "label": "Dynamic Workflow Planner",
                "agent_name": "PlanningAgent",
                "status": "COMPLETED" if tasks else wf.status,
                "node_type": "plan",
                "summary": wf.execution_plan_json.get("rationale", "Decomposed objective into DAG."),
            },
        }
    ]
    edges = []
    for t in tasks:
        out_json = t.output_json or {}
        nodes.append(
            {
                "id": t.task_key,
                "type": t.node_type,
                "wave_index": t.wave_index,
                "data": {
                    "task_key": t.task_key,
                    "label": t.name,
                    "description": t.description,
                    "agent_name": t.agent_name,
                    "status": t.status,
                    "node_type": t.node_type,
                    "duration_ms": t.duration_ms,
                    "retries": t.retries,
                    "summary": out_json.get("decision_summary", ""),
                    "evidence": out_json.get("evidence", []),
                    "allowed_tools": t.allowed_tools_json,
                },
            }
        )
        deps = t.depends_on_json or []
        if not deps:
            edges.append({"id": f"e-plan-{t.task_key}", "source": "plan", "target": t.task_key})
        else:
            for d in deps:
                edges.append({"id": f"e-{d}-{t.task_key}", "source": d, "target": t.task_key})

    return {
        "workflow": _serialize_workflow(wf),
        "tasks": [
            {
                "id": t.id,
                "task_key": t.task_key,
                "name": t.name,
                "description": t.description,
                "agent_name": t.agent_name,
                "depends_on": t.depends_on_json,
                "allowed_tools": t.allowed_tools_json,
                "node_type": t.node_type,
                "wave_index": t.wave_index,
                "status": t.status,
                "retries": t.retries,
                "duration_ms": t.duration_ms,
                "output": t.output_json,
                "error_message": t.error_message,
            }
            for t in tasks
        ],
        "graph": {"nodes": nodes, "edges": edges},
        "agent_executions": [
            {
                "id": ae.id,
                "agent_name": ae.agent_name,
                "status": ae.status,
                "decision_summary": ae.decision_summary,
                "confidence": ae.confidence,
                "tokens_in": ae.tokens_in,
                "tokens_out": ae.tokens_out,
                "inference_ms": ae.inference_ms,
                "duration_ms": ae.duration_ms,
                "provider": ae.provider,
                "model": ae.model,
                "output_summary": ae.output_summary_json,
                "started_at": ae.started_at.isoformat(),
            }
            for ae in agent_execs
        ],
        "tool_executions": [
            {
                "id": te.id,
                "agent_name": te.agent_name,
                "tool_name": te.tool_name,
                "status": te.status,
                "input": te.input_json,
                "output": te.output_json,
                "error_message": te.error_message,
                "duration_ms": te.duration_ms,
                "executed_at": te.executed_at.isoformat(),
            }
            for te in tool_execs
        ],
        "approvals": [
            {
                "id": a.id,
                "title": a.title,
                "action_type": a.action_type,
                "status": a.status,
                "risk_level": a.risk_level,
                "business_justification": a.business_justification,
                "supporting_evidence": a.supporting_evidence_json,
                "proposed_action": a.proposed_action_json,
                "expected_impact": a.expected_impact,
                "responsible_agent": a.responsible_agent,
                "decision_notes": a.decision_notes,
                "verification": a.verification_json,
                "created_at": a.created_at.isoformat(),
                "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            }
            for a in approvals
        ],
        "events": [
            {
                "id": ev.id,
                "seq": ev.seq,
                "event_type": ev.event_type,
                "agent_name": ev.agent_name,
                "task_key": ev.task_key,
                "message": ev.message,
                "payload": ev.payload_json,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in events
        ],
        "checkpoints": list_checkpoints(db, wf.id),
    }


@router.post("/{workflow_id}/cancel")
def cancel_workflow_endpoint(
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wf = db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("Workflow not found.")
    assert_org_access(user, wf.organization_id)
    if wf.status in (WorkflowStatus.COMPLETED.value, WorkflowStatus.FAILED.value, WorkflowStatus.CANCELLED.value):
        raise ConflictError(f"Cannot cancel workflow in terminal status '{wf.status}'.")
    updated = cancel_workflow(db, wf, user.id)
    return _serialize_workflow(updated)


@router.get("/{workflow_id}/events")
async def stream_workflow_events(
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wf = db.get(Workflow, workflow_id)
    if not wf:
        raise NotFoundError("Workflow not found.")
    assert_org_access(user, wf.organization_id)

    async def event_generator():
        queue = broker.subscribe(workflow_id)
        try:
            # Replay persisted events first so late joiners see full timeline
            with SessionLocal() as sdb:
                past = (
                    sdb.query(WorkflowEvent)
                    .filter(WorkflowEvent.workflow_id == workflow_id)
                    .order_by(WorkflowEvent.seq.asc())
                    .all()
                )
                last_seq = 0
                for ev in past:
                    last_seq = ev.seq
                    yield format_sse(
                        {
                            "id": ev.id,
                            "workflow_id": ev.workflow_id,
                            "seq": ev.seq,
                            "event_type": ev.event_type,
                            "agent_name": ev.agent_name,
                            "task_key": ev.task_key,
                            "message": ev.message,
                            "payload": ev.payload_json,
                            "created_at": ev.created_at.isoformat(),
                        }
                    )
            while True:
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                    if ev.get("seq", 0) > last_seq:
                        last_seq = ev["seq"]
                        yield format_sse(ev)
                    if ev.get("event_type") in ("workflow_finished", "workflow_failed", "workflow_cancelled"):
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    with SessionLocal() as sdb:
                        cur = sdb.get(Workflow, workflow_id)
                        if cur and cur.status in (
                            WorkflowStatus.COMPLETED.value,
                            WorkflowStatus.FAILED.value,
                            WorkflowStatus.CANCELLED.value,
                        ):
                            break
        finally:
            broker.unsubscribe(workflow_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
