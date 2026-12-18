"""Unified workflow event persistence + live SSE fan-out broker (Redis optional, in-memory fallback)."""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models.entities import ExecutionAuditLog, WorkflowEvent
from app.security.redaction import redact_data

logger = get_logger(__name__)


class EventBroker:
    """In-process async pub/sub broker for Server-Sent Events streaming."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, workflow_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=256)
        self._subscribers[workflow_id].add(queue)
        return queue

    def unsubscribe(self, workflow_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(workflow_id)
        if subs and queue in subs:
            subs.remove(queue)
            if not subs:
                self._subscribers.pop(workflow_id, None)

    def publish(self, workflow_id: str, event_dict: dict[str, Any]) -> None:
        subs = self._subscribers.get(workflow_id)
        if not subs:
            return
        for queue in list(subs):
            try:
                queue.put_nowait(event_dict)
            except asyncio.QueueFull:
                logger.warning("Dropping SSE event for workflow %s due to slow consumer", workflow_id)


broker = EventBroker()


def emit_event(
    db: Session,
    *,
    workflow_id: str,
    event_type: str,
    message: str,
    agent_name: str | None = None,
    task_key: str | None = None,
    payload: dict[str, Any] | None = None,
) -> WorkflowEvent:
    max_seq = (
        db.query(func.max(WorkflowEvent.seq))
        .filter(WorkflowEvent.workflow_id == workflow_id)
        .scalar()
        or 0
    )
    safe_payload = redact_data(payload or {})
    ev = WorkflowEvent(
        workflow_id=workflow_id,
        seq=int(max_seq) + 1,
        event_type=event_type,
        agent_name=agent_name,
        task_key=task_key,
        message=message,
        payload_json=safe_payload,
        created_at=datetime.now(timezone.utc),
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)

    event_dict = {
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
    broker.publish(workflow_id, event_dict)
    return ev


def record_audit_log(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str,
    organization_id: str | None = None,
    workflow_id: str | None = None,
    actor_user_id: str | None = None,
    actor_agent: str | None = None,
    details: dict[str, Any] | None = None,
) -> ExecutionAuditLog:
    entry = ExecutionAuditLog(
        organization_id=organization_id,
        workflow_id=workflow_id,
        actor_user_id=actor_user_id,
        actor_agent=actor_agent,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details_json=redact_data(details or {}),
    )
    db.add(entry)
    db.commit()
    return entry


def format_sse(event_dict: dict[str, Any]) -> str:
    return f"id: {event_dict.get('seq', 0)}\nevent: {event_dict.get('event_type', 'update')}\ndata: {json.dumps(event_dict, default=str)}\n\n"
