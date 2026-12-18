"""Real database-derived analytics and observability metrics (zero fabricated values)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents.factory import get_agent_registry
from app.models.entities import (
    AgentExecution,
    ApprovalRequest,
    ApprovalStatus,
    EvaluationRun,
    ToolExecution,
    Workflow,
    WorkflowStatus,
)


def compute_dashboard_metrics(db: Session, organization_id: str) -> dict[str, Any]:
    workflows = db.query(Workflow).filter(Workflow.organization_id == organization_id).all()
    total_wf = len(workflows)
    active_wf = sum(
        1
        for w in workflows
        if w.status in (WorkflowStatus.PENDING.value, WorkflowStatus.PLANNING.value, WorkflowStatus.RUNNING.value)
    )
    completed_wf = sum(1 for w in workflows if w.status == WorkflowStatus.COMPLETED.value)
    failed_wf = sum(1 for w in workflows if w.status == WorkflowStatus.FAILED.value)
    waiting_wf = sum(1 for w in workflows if w.status == WorkflowStatus.WAITING_APPROVAL.value)

    pending_approvals = (
        db.query(func.count(ApprovalRequest.id))
        .filter(
            ApprovalRequest.organization_id == organization_id,
            ApprovalRequest.status == ApprovalStatus.PENDING.value,
        )
        .scalar()
        or 0
    )

    durations = [w.duration_ms for w in workflows if w.status == WorkflowStatus.COMPLETED.value and w.duration_ms > 0]
    avg_exec_ms = round(sum(durations) / len(durations), 2) if durations else 0.0

    total_tokens_in = sum(w.total_tokens_in for w in workflows)
    total_tokens_out = sum(w.total_tokens_out for w in workflows)
    total_model_calls = sum(w.model_call_count for w in workflows)
    total_inference_ms = sum(w.total_inference_ms for w in workflows)
    avg_inference_ms = round(total_inference_ms / total_model_calls, 2) if total_model_calls > 0 else 0.0
    total_retries = sum(w.retry_count for w in workflows)

    # Tool stats
    wf_ids = [w.id for w in workflows]
    if wf_ids:
        tool_execs = db.query(ToolExecution).filter(ToolExecution.workflow_id.in_(wf_ids)).all()
        agent_execs = db.query(AgentExecution).filter(AgentExecution.workflow_id.in_(wf_ids)).all()
    else:
        tool_execs = []
        agent_execs = []

    total_tools = len(tool_execs)
    ok_tools = sum(1 for t in tool_execs if t.status == "SUCCESS")
    tool_success_rate = round((ok_tools / total_tools) * 100.0, 2) if total_tools > 0 else 0.0

    # Agent utilization
    registry = get_agent_registry()
    agent_stats_map: dict[str, list[AgentExecution]] = defaultdict(list)
    for ae in agent_execs:
        agent_stats_map[ae.agent_name].append(ae)

    agent_utilization = []
    for name, agent in registry.items():
        runs = agent_stats_map.get(name, [])
        ok = sum(1 for r in runs if r.status in ("COMPLETED", "WAITING_APPROVAL"))
        avg_dur = round(sum(r.duration_ms for r in runs) / len(runs), 2) if runs else 0.0
        agent_utilization.append(
            {
                "agent_name": name,
                "role": agent.role,
                "executions": len(runs),
                "success_rate_pct": round((ok / len(runs)) * 100.0, 2) if runs else 0.0,
                "avg_duration_ms": avg_dur,
                "total_tokens": sum(r.tokens_in + r.tokens_out for r in runs),
            }
        )

    success_rate = round((completed_wf / total_wf) * 100.0, 2) if total_wf > 0 else 0.0
    retry_rate = round((total_retries / total_wf), 2) if total_wf > 0 else 0.0

    # Latest evaluation summary
    latest_eval = db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).first()
    eval_summary = None
    if latest_eval:
        eval_summary = {
            "id": latest_eval.id,
            "mode": latest_eval.mode,
            "provider": latest_eval.provider,
            "model": latest_eval.model,
            "total_scenarios": latest_eval.total_scenarios,
            "passed_scenarios": latest_eval.passed_scenarios,
            "task_completion_rate": latest_eval.task_completion_rate,
            "tool_success_rate": latest_eval.tool_success_rate,
            "retry_recovery_rate": latest_eval.retry_recovery_rate,
            "avg_execution_ms": latest_eval.avg_execution_ms,
            "created_at": latest_eval.created_at.isoformat(),
        }

    # Tool breakdown for analytics chart
    tool_counts: dict[str, dict[str, Any]] = defaultdict(lambda: {"tool_name": "", "total": 0, "success": 0, "avg_ms": 0.0, "sum_ms": 0.0})
    for te in tool_execs:
        entry = tool_counts[te.tool_name]
        entry["tool_name"] = te.tool_name
        entry["total"] += 1
        if te.status == "SUCCESS":
            entry["success"] += 1
        entry["sum_ms"] += te.duration_ms
    tool_breakdown = []
    for entry in sorted(tool_counts.values(), key=lambda x: x["total"], reverse=True):
        tool_breakdown.append(
            {
                "tool_name": entry["tool_name"],
                "total": entry["total"],
                "success": entry["success"],
                "success_rate_pct": round((entry["success"] / entry["total"]) * 100.0, 2) if entry["total"] else 0.0,
                "avg_ms": round(entry["sum_ms"] / entry["total"], 2) if entry["total"] else 0.0,
            }
        )

    return {
        "total_workflows": total_wf,
        "active_workflows": active_wf,
        "waiting_approval_workflows": waiting_wf,
        "completed_workflows": completed_wf,
        "failed_workflows": failed_wf,
        "pending_approvals": int(pending_approvals),
        "workflow_success_rate_pct": success_rate,
        "tool_total_calls": total_tools,
        "tool_success_rate_pct": tool_success_rate,
        "retry_rate_per_workflow": retry_rate,
        "avg_execution_ms": avg_exec_ms,
        "inference_stats": {
            "total_model_calls": total_model_calls,
            "total_tokens_in": total_tokens_in,
            "total_tokens_out": total_tokens_out,
            "avg_inference_ms": avg_inference_ms,
        },
        "agent_utilization": agent_utilization,
        "tool_breakdown": tool_breakdown,
        "latest_evaluation": eval_summary,
    }
