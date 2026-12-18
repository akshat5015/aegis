"""Agent Observatory, Dashboard, Knowledge Base, Enterprise Data, Analytics & Evaluation APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.factory import get_agent_registry
from app.core.config import get_settings
from app.core.exceptions import AegisError, NotFoundError
from app.database.session import get_db
from app.evaluations.runner import run_deterministic_evaluations
from app.memory.long_term import search_workflow_memory
from app.memory.rag import ALLOWED_EXTENSIONS, extract_text_from_bytes, ingest_document, retrieve_relevant_chunks
from app.models.entities import (
    AgentExecution,
    Budget,
    Department,
    Document,
    EvaluationRun,
    ExecutionAuditLog,
    FinancialRecord,
    OperationalMetric,
    PurchaseOrder,
    User,
    UserRole,
    Vendor,
)
from app.observability.metrics import compute_dashboard_metrics
from app.providers.factory import get_embedding_provider
from app.security.auth import get_current_user, require_roles
from app.tools.base import mcp_tool_manifest
from app.tools.registry import get_tool_registry

dashboard_router = APIRouter(prefix="/dashboard", tags=["Dashboard & Analytics"])
agents_router = APIRouter(prefix="/agents", tags=["Agent Observatory"])
knowledge_router = APIRouter(prefix="/knowledge", tags=["Knowledge Base (RAG)"])
enterprise_router = APIRouter(prefix="/enterprise", tags=["Enterprise Data"])
eval_router = APIRouter(prefix="/evaluations", tags=["Evaluations"])


@dashboard_router.get("/overview")
def dashboard_overview(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return compute_dashboard_metrics(db, user.organization_id)


@dashboard_router.get("/audit-logs")
def audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ExecutionAuditLog)
        .filter(ExecutionAuditLog.organization_id == user.organization_id)
        .order_by(desc(ExecutionAuditLog.created_at))
        .limit(limit)
        .all()
    )
    return {
        "logs": [
            {
                "id": r.id,
                "action": r.action,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "workflow_id": r.workflow_id,
                "actor_agent": r.actor_agent,
                "actor_user_id": r.actor_user_id,
                "details": r.details_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@agents_router.get("")
def list_agents(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    registry = get_agent_registry()
    agents_out = []
    for name, agent in registry.items():
        recent = (
            db.query(AgentExecution)
            .filter(AgentExecution.agent_name == name)
            .order_by(desc(AgentExecution.started_at))
            .limit(10)
            .all()
        )
        all_execs = db.query(AgentExecution).filter(AgentExecution.agent_name == name).all()
        total = len(all_execs)
        ok = sum(1 for e in all_execs if e.status in ("COMPLETED", "WAITING_APPROVAL"))
        avg_ms = round(sum(e.duration_ms for e in all_execs) / total, 2) if total else 0.0
        running = next((e for e in recent if e.status == "RUNNING"), None)
        agents_out.append(
            {
                **agent.metadata(),
                "current_status": "RUNNING" if running else "IDLE",
                "current_task": running.decision_summary if running else None,
                "total_executions": total,
                "success_rate_pct": round((ok / total) * 100.0, 2) if total else 0.0,
                "avg_duration_ms": avg_ms,
                "recent_executions": [
                    {
                        "id": e.id,
                        "workflow_id": e.workflow_id,
                        "status": e.status,
                        "decision_summary": e.decision_summary,
                        "confidence": e.confidence,
                        "duration_ms": e.duration_ms,
                        "provider": e.provider,
                        "model": e.model,
                        "started_at": e.started_at.isoformat(),
                    }
                    for e in recent[:5]
                ],
            }
        )
    return {"agents": agents_out, "tools": get_tool_registry().list_tools(), "mcp_manifest": mcp_tool_manifest(get_tool_registry())}


@knowledge_router.get("/documents")
def list_documents(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = (
        db.query(Document)
        .filter(Document.organization_id == user.organization_id)
        .order_by(desc(Document.created_at))
        .all()
    )
    embedder = get_embedding_provider().health_check()
    return {
        "embedding_backend": embedder,
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "filename": d.filename,
                "doc_type": d.doc_type,
                "status": d.status,
                "chunk_count": d.chunk_count,
                "embedding_model": d.embedding_model,
                "metadata": d.metadata_json,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ],
    }


@knowledge_router.post("/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    doc_type: str = Form(default="GENERAL"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    filename = file.filename or "document.txt"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise AegisError(f"Unsupported extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}")

    raw = await file.read()
    if len(raw) > settings.max_upload_size_mb * 1024 * 1024:
        raise AegisError(f"File exceeds maximum size of {settings.max_upload_size_mb} MB.")

    text = extract_text_from_bytes(filename, raw)
    doc = ingest_document(
        db,
        organization_id=user.organization_id,
        title=title.strip() or filename,
        filename=filename,
        text=text,
        doc_type=doc_type,
        mime_type=file.content_type or "text/plain",
        uploaded_by=user.id,
    )
    return {
        "id": doc.id,
        "title": doc.title,
        "filename": doc.filename,
        "doc_type": doc.doc_type,
        "status": doc.status,
        "chunk_count": doc.chunk_count,
        "embedding_model": doc.embedding_model,
    }


@knowledge_router.delete("/documents/{document_id}")
def delete_document(
    document_id: str,
    user: User = Depends(require_roles([UserRole.ADMIN, UserRole.MANAGER])),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, document_id)
    if not doc or doc.organization_id != user.organization_id:
        raise NotFoundError("Document not found.")
    db.delete(doc)
    db.commit()
    return {"deleted": True, "id": document_id}


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    doc_type: str | None = None
    top_k: int = Field(default=5, ge=1, le=15)


@knowledge_router.post("/search")
def semantic_search(
    payload: SearchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    results = retrieve_relevant_chunks(
        db,
        organization_id=user.organization_id,
        query=payload.query,
        doc_type=payload.doc_type,
        top_k=payload.top_k,
    )
    memory = search_workflow_memory(
        db,
        organization_id=user.organization_id,
        query=payload.query,
        top_k=3,
    )
    return {"query": payload.query, "chunks": results, "workflow_memory": memory}


@enterprise_router.get("/summary")
def enterprise_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    depts = db.query(Department).filter(Department.organization_id == user.organization_id).all()
    budgets = db.query(Budget).join(Department).filter(Department.organization_id == user.organization_id).all()
    vendors = db.query(Vendor).filter(Vendor.organization_id == user.organization_id).all()
    pos = db.query(PurchaseOrder).filter(PurchaseOrder.organization_id == user.organization_id).order_by(desc(PurchaseOrder.created_at)).all()
    fin_count = db.query(FinancialRecord).filter(FinancialRecord.organization_id == user.organization_id).count()
    metric_count = db.query(OperationalMetric).filter(OperationalMetric.organization_id == user.organization_id).count()
    return {
        "departments": [{"code": d.code, "name": d.name, "head": d.head_name, "headcount": d.headcount} for d in depts],
        "budgets": [
            {
                "department_id": b.department_id,
                "fiscal_period": b.fiscal_period,
                "category": b.category,
                "allocated": float(b.allocated_amount),
                "committed": float(b.committed_amount),
                "spent": float(b.spent_amount),
            }
            for b in budgets
        ],
        "vendors": [
            {
                "code": v.code,
                "name": v.name,
                "category": v.category,
                "status": v.status,
                "reliability_score": v.reliability_score,
                "avg_lead_time_days": v.avg_lead_time_days,
                "unit_price_laptop": float(v.unit_price_laptop) if v.unit_price_laptop else None,
                "bulk_discount_pct": v.bulk_discount_pct,
            }
            for v in vendors
        ],
        "purchase_orders": [
            {
                "po_number": p.po_number,
                "item_description": p.item_description,
                "quantity": p.quantity,
                "total_amount": float(p.total_amount),
                "status": p.status,
                "workflow_id": p.workflow_id,
            }
            for p in pos
        ],
        "counts": {"financial_records": fin_count, "operational_metrics": metric_count},
    }


@eval_router.get("/runs")
def list_evaluation_runs(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    runs = db.query(EvaluationRun).order_by(desc(EvaluationRun.created_at)).limit(20).all()
    return {
        "runs": [
            {
                "id": r.id,
                "mode": r.mode,
                "provider": r.provider,
                "model": r.model,
                "total_scenarios": r.total_scenarios,
                "passed_scenarios": r.passed_scenarios,
                "task_completion_rate": r.task_completion_rate,
                "tool_success_rate": r.tool_success_rate,
                "retry_recovery_rate": r.retry_recovery_rate,
                "avg_execution_ms": r.avg_execution_ms,
                "avg_inference_ms": r.avg_inference_ms,
                "results": r.results_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in runs
        ]
    }


@eval_router.post("/run")
async def trigger_evaluation_run(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await run_deterministic_evaluations(db, persist=True)
