"""Human-in-the-Loop Approval Center API (strict RBAC: MANAGER/ADMIN decide)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.database.session import get_db
from app.models.entities import ApprovalRequest, ApprovalStatus, User, UserRole
from app.observability.events import record_audit_log
from app.orchestration.runner import resume_workflow_after_approval
from app.security.auth import assert_org_access, get_current_user, require_roles

router = APIRouter(prefix="/approvals", tags=["Approvals"])


class DecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(APPROVE|REJECT|REQUEST_MODIFICATION)$")
    notes: str = Field(default="", max_length=1000)
    modification_payload: dict[str, Any] | None = None


def _serialize(a: ApprovalRequest) -> dict[str, Any]:
    return {
        "id": a.id,
        "workflow_id": a.workflow_id,
        "task_key": a.task_key,
        "action_type": a.action_type,
        "title": a.title,
        "proposed_action": a.proposed_action_json,
        "business_justification": a.business_justification,
        "supporting_evidence": a.supporting_evidence_json,
        "risk_level": a.risk_level,
        "expected_impact": a.expected_impact,
        "responsible_agent": a.responsible_agent,
        "status": a.status,
        "decided_by": a.decided_by,
        "decision_notes": a.decision_notes,
        "modification_payload": a.modification_payload_json,
        "decided_at": a.decided_at.isoformat() if a.decided_at else None,
        "executed_at": a.executed_at.isoformat() if a.executed_at else None,
        "verification": a.verification_json,
        "created_at": a.created_at.isoformat(),
    }


@router.get("")
def list_approvals(
    status: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(ApprovalRequest).filter(ApprovalRequest.organization_id == user.organization_id)
    if status:
        q = q.filter(ApprovalRequest.status == status.upper())
    rows = q.order_by(desc(ApprovalRequest.created_at)).all()
    return {"count": len(rows), "approvals": [_serialize(a) for a in rows]}


@router.post("/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    payload: DecisionRequest,
    user: User = Depends(require_roles([UserRole.ADMIN, UserRole.MANAGER])),
    db: Session = Depends(get_db),
):
    req = db.get(ApprovalRequest, approval_id)
    if not req:
        raise NotFoundError("Approval request not found.")
    assert_org_access(user, req.organization_id)

    if req.status in (ApprovalStatus.APPROVED.value, ApprovalStatus.REJECTED.value):
        raise ConflictError(f"Approval request has already been decided ({req.status}).")

    status_map = {
        "APPROVE": ApprovalStatus.APPROVED.value,
        "REJECT": ApprovalStatus.REJECTED.value,
        "REQUEST_MODIFICATION": ApprovalStatus.MODIFICATION_REQUESTED.value,
    }
    req.status = status_map[payload.decision]
    req.decided_by = user.id
    req.decision_notes = payload.notes
    if payload.modification_payload:
        req.modification_payload_json = payload.modification_payload
    req.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(req)

    record_audit_log(
        db,
        action=f"APPROVAL_{req.status}",
        entity_type="approval_request",
        entity_id=req.id,
        organization_id=user.organization_id,
        workflow_id=req.workflow_id,
        actor_user_id=user.id,
        details={"decision": payload.decision, "notes": payload.notes},
    )

    # Resume the original LangGraph checkpoint synchronously so callers see verified state!
    wf_state = await resume_workflow_after_approval(db, req)
    db.refresh(req)
    return {
        "approval": _serialize(req),
        "workflow_status": wf_state.workflow_status,
        "final_result": wf_state.final_result,
    }
