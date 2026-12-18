"""PostgreSQL/SQLAlchemy-backed workflow checkpoint persistence."""

from __future__ import annotations

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.models.entities import WorkflowCheckpoint
from app.orchestration.state import WorkflowState


def save_checkpoint(db: Session, state: WorkflowState, node_name: str) -> WorkflowCheckpoint:
    max_ver = (
        db.query(func.max(WorkflowCheckpoint.version))
        .filter(WorkflowCheckpoint.workflow_id == state.workflow_id)
        .scalar()
        or 0
    )
    ckpt = WorkflowCheckpoint(
        workflow_id=state.workflow_id,
        version=int(max_ver) + 1,
        node_name=node_name,
        state_json=state.model_dump(mode="json"),
    )
    db.add(ckpt)
    db.commit()
    db.refresh(ckpt)
    return ckpt


def load_latest_checkpoint(db: Session, workflow_id: str) -> tuple[WorkflowState, str, int] | None:
    ckpt = (
        db.query(WorkflowCheckpoint)
        .filter(WorkflowCheckpoint.workflow_id == workflow_id)
        .order_by(desc(WorkflowCheckpoint.version))
        .first()
    )
    if not ckpt:
        return None
    state = WorkflowState.model_validate(ckpt.state_json)
    return state, ckpt.node_name, ckpt.version


def list_checkpoints(db: Session, workflow_id: str) -> list[dict]:
    rows = (
        db.query(WorkflowCheckpoint)
        .filter(WorkflowCheckpoint.workflow_id == workflow_id)
        .order_by(WorkflowCheckpoint.version.asc())
        .all()
    )
    return [
        {
            "id": r.id,
            "version": r.version,
            "node_name": r.node_name,
            "workflow_status": (r.state_json or {}).get("workflow_status"),
            "iteration_count": (r.state_json or {}).get("iteration_count", 0),
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
