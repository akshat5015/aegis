"""Long-term workflow memory persistence and semantic retrieval."""

from __future__ import annotations

from typing import Any

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.entities import WorkflowMemory
from app.providers.embeddings import cosine_similarity
from app.providers.factory import get_embedding_provider


def save_workflow_memory(
    db: Session,
    *,
    organization_id: str,
    workflow_id: str,
    scenario_key: str | None,
    objective: str,
    summary: str,
    key_decisions: list[str],
    metrics_snapshot: dict[str, Any],
    tags: list[str] | None = None,
) -> WorkflowMemory:
    existing = db.query(WorkflowMemory).filter(WorkflowMemory.workflow_id == workflow_id).first()
    embedder = get_embedding_provider()
    vector = embedder.embed_query(f"{objective}\n{summary}\n{' '.join(key_decisions)}")
    if existing:
        existing.summary = summary
        existing.key_decisions_json = key_decisions
        existing.metrics_snapshot_json = metrics_snapshot
        existing.tags_json = tags or []
        existing.embedding = vector
        db.commit()
        db.refresh(existing)
        return existing

    mem = WorkflowMemory(
        organization_id=organization_id,
        workflow_id=workflow_id,
        scenario_key=scenario_key,
        objective=objective,
        summary=summary,
        key_decisions_json=key_decisions,
        metrics_snapshot_json=metrics_snapshot,
        tags_json=tags or [],
        embedding=vector,
    )
    db.add(mem)
    db.commit()
    db.refresh(mem)
    return mem


def search_workflow_memory(
    db: Session,
    *,
    organization_id: str,
    query: str,
    top_k: int = 5,
    min_score: float = 0.05,
) -> list[dict[str, Any]]:
    records = (
        db.query(WorkflowMemory)
        .filter(WorkflowMemory.organization_id == organization_id)
        .order_by(desc(WorkflowMemory.created_at))
        .limit(100)
        .all()
    )
    if not records:
        return []
    embedder = get_embedding_provider()
    qvec = embedder.embed_query(query)
    scored: list[tuple[float, WorkflowMemory]] = []
    q_terms = {t for t in query.lower().split() if len(t) > 2}
    for rec in records:
        sim = cosine_similarity(qvec, rec.embedding or [])
        text_blob = f"{rec.objective} {rec.summary} {' '.join(rec.tags_json or [])}".lower()
        lexical_hits = sum(1 for t in q_terms if t in text_blob) / max(len(q_terms), 1)
        combined = max(sim, 0.45 * sim + 0.55 * lexical_hits)
        if combined >= min_score or len(records) <= 3:
            scored.append((combined, rec))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "workflow_id": rec.workflow_id,
            "scenario_key": rec.scenario_key,
            "objective": rec.objective,
            "summary": rec.summary,
            "key_decisions": rec.key_decisions_json,
            "metrics_snapshot": rec.metrics_snapshot_json,
            "tags": rec.tags_json,
            "relevance_score": round(score, 4),
            "created_at": rec.created_at.isoformat(),
        }
        for score, rec in scored[:top_k]
    ]
