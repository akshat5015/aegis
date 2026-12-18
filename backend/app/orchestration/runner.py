"""Workflow execution runner: start, resume from checkpoint after HITL approval, cancel, recover."""

from __future__ import annotations

import time
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import (
    ApprovalRequest,
    ApprovalStatus,
    TaskStatus,
    Workflow,
    WorkflowStatus,
    WorkflowTask,
)
from app.observability.events import emit_event, record_audit_log
from app.orchestration.checkpointer import load_latest_checkpoint, save_checkpoint
from app.orchestration.graph import get_compiled_graph
from app.orchestration.state import WorkflowState


async def run_workflow_initial(db: Session, workflow: Workflow) -> WorkflowState:
    settings = get_settings()
    state = WorkflowState(
        workflow_id=workflow.id,
        organization_id=workflow.organization_id,
        user_id=workflow.user_id,
        objective=workflow.objective,
        scenario_key=workflow.scenario_key or "auto",
        mode=workflow.mode,
        workflow_status=WorkflowStatus.PENDING.value,
        max_retries=settings.workflow_max_retries,
        max_iterations=settings.workflow_max_iterations,
        max_duration_seconds=settings.workflow_max_duration_seconds,
        max_model_calls=settings.workflow_max_model_calls,
        started_epoch=time.time(),
    )
    save_checkpoint(db, state, "initial")
    graph = get_compiled_graph()
    result = await graph.ainvoke(
        {"wf_state": state.model_dump(mode="json"), "route": "plan"},
        config={"recursion_limit": 40},
    )
    return WorkflowState.model_validate(result["wf_state"])


async def resume_workflow_after_approval(
    db: Session,
    approval: ApprovalRequest,
) -> WorkflowState:
    """Resume the original persisted LangGraph checkpoint after human approval or rejection."""
    loaded = load_latest_checkpoint(db, approval.workflow_id)
    if not loaded:
        raise ValueError(f"No checkpoint found for workflow {approval.workflow_id}.")
    state, _node_name, _version = loaded

    if approval.status == ApprovalStatus.MODIFICATION_REQUESTED.value:
        # Keep workflow paused until final APPROVE/REJECT decision
        emit_event(
            db,
            workflow_id=approval.workflow_id,
            event_type="approval_modification_requested",
            task_key=approval.task_key,
            message=f"Modification requested on approval '{approval.title}'. Waiting for updated sign-off.",
            payload={"approval_id": approval.id, "notes": approval.decision_notes},
        )
        return state

    # Update checkpoint state so downstream execution/verification sees the decision
    state.pending_approvals = [a for a in state.pending_approvals if a != approval.id]
    state.shared_context["approval_id"] = approval.id
    state.shared_context["approval_status"] = approval.status
    state.workflow_status = WorkflowStatus.RUNNING.value
    # Reset execution clock so human approval wait time does not count against run timeout
    state.started_epoch = time.time()

    if approval.task_key in state.task_registry:
        state.task_registry[approval.task_key]["status"] = TaskStatus.COMPLETED.value
    if approval.task_key in state.agent_outputs:
        state.agent_outputs[approval.task_key].setdefault("findings", {})["approval_status"] = approval.status

    wf = db.get(Workflow, approval.workflow_id)
    if wf:
        wf.status = WorkflowStatus.RUNNING.value
    db_task = (
        db.query(WorkflowTask)
        .filter(
            WorkflowTask.workflow_id == approval.workflow_id,
            WorkflowTask.task_key == approval.task_key,
        )
        .first()
    )
    if db_task:
        db_task.status = TaskStatus.COMPLETED.value
        db_task.completed_at = datetime.now(timezone.utc)
    db.commit()

    save_checkpoint(db, state, "resumed_after_approval")
    emit_event(
        db,
        workflow_id=approval.workflow_id,
        event_type="approval_decided",
        task_key=approval.task_key,
        message=f"Approval '{approval.title}' marked {approval.status}. Resuming workflow checkpoint.",
        payload={"approval_id": approval.id, "status": approval.status},
    )

    graph = get_compiled_graph()
    result = await graph.ainvoke(
        {"wf_state": state.model_dump(mode="json"), "route": "execute"},
        config={"recursion_limit": 40},
    )
    return WorkflowState.model_validate(result["wf_state"])


def cancel_workflow(db: Session, workflow: Workflow, actor_user_id: str) -> Workflow:
    workflow.status = WorkflowStatus.CANCELLED.value
    workflow.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(workflow)
    emit_event(
        db,
        workflow_id=workflow.id,
        event_type="workflow_cancelled",
        message="Workflow cancelled by authorized user.",
    )
    record_audit_log(
        db,
        action="WORKFLOW_CANCELLED",
        entity_type="workflow",
        entity_id=workflow.id,
        organization_id=workflow.organization_id,
        workflow_id=workflow.id,
        actor_user_id=actor_user_id,
    )
    return workflow
