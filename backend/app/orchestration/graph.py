"""LangGraph-powered stateful multi-agent orchestration engine.

Supports:
- Dynamic DAG planning via PlanningAgent
- Dependency-aware parallel wave execution (asyncio.gather)
- Conditional routing (continue / pause for approval / finalize / abort)
- Automatic retries with bounded retry_counters
- Configurable execution limits (retries, iterations, duration, model calls)
- Cancellation checks
- PostgreSQL-backed checkpoint persistence (survives restarts)
- Human-in-the-loop pause & resume from exact checkpoint
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.base import AgentTaskContext
from app.agents.factory import get_agent_registry
from app.agents.planning import PlanningAgent, assign_waves
from app.core.logging import get_logger
from app.database.session import SessionLocal
from app.memory.long_term import save_workflow_memory
from app.models.entities import (
    AgentExecution,
    TaskStatus,
    Workflow,
    WorkflowStatus,
    WorkflowTask,
)
from app.observability.events import emit_event, record_audit_log
from app.orchestration.checkpointer import save_checkpoint
from app.orchestration.state import WorkflowState
from app.providers.factory import build_llm_provider
from app.tools.registry import get_tool_registry

logger = get_logger(__name__)


class GraphEnvelope(TypedDict):
    wf_state: dict[str, Any]
    route: str


def _is_cancelled(workflow_id: str) -> bool:
    with SessionLocal() as db:
        wf = db.get(Workflow, workflow_id)
        return wf is not None and wf.status == WorkflowStatus.CANCELLED.value


def _check_limits(state: WorkflowState) -> str | None:
    if state.iteration_count >= state.max_iterations:
        return f"Max workflow iterations exceeded ({state.max_iterations})."
    if state.model_call_count >= state.max_model_calls:
        return f"Max model calls exceeded ({state.max_model_calls})."
    if state.started_epoch > 0 and (time.time() - state.started_epoch) > state.max_duration_seconds:
        return f"Max workflow duration exceeded ({state.max_duration_seconds}s)."
    return None


async def _plan_node(envelope: GraphEnvelope) -> GraphEnvelope:
    state = WorkflowState.model_validate(envelope["wf_state"])
    if state.execution_plan and state.task_registry:
        # Already planned (resuming from checkpoint)
        return {"wf_state": state.model_dump(mode="json"), "route": "execute"}

    if _is_cancelled(state.workflow_id):
        state.workflow_status = WorkflowStatus.CANCELLED.value
        return {"wf_state": state.model_dump(mode="json"), "route": "stop"}

    llm = build_llm_provider(force_mode=state.mode)
    registry = get_tool_registry()
    planner = PlanningAgent()

    with SessionLocal() as db:
        wf = db.get(Workflow, state.workflow_id)
        if wf:
            wf.status = WorkflowStatus.PLANNING.value
            wf.started_at = datetime.now(timezone.utc)
            db.commit()
        emit_event(
            db,
            workflow_id=state.workflow_id,
            event_type="agent_started",
            agent_name="PlanningAgent",
            message="PlanningAgent analyzing objective and generating dynamic execution DAG.",
        )

    plan, meta = await planner.build_plan(
        objective=state.objective,
        scenario_hint=state.scenario_key if state.scenario_key != "auto" else None,
        available_tools=registry.list_names(),
        llm=llm,
    )
    waves = assign_waves(plan.tasks)
    state.scenario_key = plan.scenario_key
    state.execution_plan = plan.model_dump()
    state.model_call_count += 1
    state.total_tokens_in += int(meta.get("tokens_in", 0))
    state.total_tokens_out += int(meta.get("tokens_out", 0))
    state.total_inference_ms += float(meta.get("inference_ms", 0.0))
    state.workflow_status = WorkflowStatus.RUNNING.value

    task_registry: dict[str, dict[str, Any]] = {}
    with SessionLocal() as db:
        wf = db.get(Workflow, state.workflow_id)
        if wf:
            wf.scenario_key = plan.scenario_key
            wf.execution_plan_json = state.execution_plan
            wf.provider_used = meta.get("provider", state.mode)
            wf.model_used = meta.get("model", "deterministic-fixture")
            wf.status = WorkflowStatus.RUNNING.value
            wf.model_call_count = state.model_call_count
            wf.total_tokens_in = state.total_tokens_in
            wf.total_tokens_out = state.total_tokens_out
            wf.total_inference_ms = state.total_inference_ms

        for t in plan.tasks:
            existing = (
                db.query(WorkflowTask)
                .filter(WorkflowTask.workflow_id == state.workflow_id, WorkflowTask.task_key == t.task_key)
                .first()
            )
            if not existing:
                db_task = WorkflowTask(
                    workflow_id=state.workflow_id,
                    task_key=t.task_key,
                    name=t.name,
                    description=t.description,
                    agent_name=t.agent_name,
                    depends_on_json=t.depends_on,
                    allowed_tools_json=t.allowed_tools,
                    node_type=t.node_type,
                    wave_index=waves[t.task_key],
                    status=TaskStatus.PENDING.value,
                )
                db.add(db_task)
                db.flush()
                task_id = db_task.id
            else:
                task_id = existing.id
            task_registry[t.task_key] = {
                "id": task_id,
                "task_key": t.task_key,
                "name": t.name,
                "description": t.description,
                "agent_name": t.agent_name,
                "depends_on": t.depends_on,
                "allowed_tools": t.allowed_tools,
                "node_type": t.node_type,
                "wave_index": waves[t.task_key],
                "status": TaskStatus.PENDING.value,
            }
        db.commit()

        state.task_registry = task_registry
        save_checkpoint(db, state, "plan_node")
        emit_event(
            db,
            workflow_id=state.workflow_id,
            event_type="plan_generated",
            agent_name="PlanningAgent",
            message=f"Generated {len(plan.tasks)}-task DAG across {max(waves.values(), default=0) + 1} execution wave(s).",
            payload={"scenario_key": plan.scenario_key, "task_count": len(plan.tasks), "waves": waves},
        )
        record_audit_log(
            db,
            action="WORKFLOW_PLAN_GENERATED",
            entity_type="workflow",
            entity_id=state.workflow_id,
            organization_id=state.organization_id,
            workflow_id=state.workflow_id,
            actor_user_id=state.user_id,
            actor_agent="PlanningAgent",
            details={"task_count": len(plan.tasks), "scenario_key": plan.scenario_key},
        )

    return {"wf_state": state.model_dump(mode="json"), "route": "execute"}


async def _run_single_task(
    task_info: dict[str, Any],
    state_snapshot: WorkflowState,
) -> dict[str, Any]:
    """Execute one specialized agent task with its own isolated DB session."""
    agents = get_agent_registry()
    agent = agents.get(task_info["agent_name"]) or agents["OperationsAgent"]
    llm = build_llm_provider(force_mode=state_snapshot.mode)
    registry = get_tool_registry()
    task_key = task_info["task_key"]

    with SessionLocal() as db:
        db_task = db.get(WorkflowTask, task_info["id"])
        if db_task:
            db_task.status = TaskStatus.RUNNING.value
            db_task.started_at = datetime.now(timezone.utc)
            db.commit()

        emit_event(
            db,
            workflow_id=state_snapshot.workflow_id,
            event_type="agent_started",
            agent_name=agent.name,
            task_key=task_key,
            message=f"{agent.name} started '{task_info['name']}'.",
        )

        ctx = AgentTaskContext(
            workflow_id=state_snapshot.workflow_id,
            organization_id=state_snapshot.organization_id,
            user_id=state_snapshot.user_id,
            objective=state_snapshot.objective,
            scenario_key=state_snapshot.scenario_key,
            task_id=task_info["id"],
            task_key=task_key,
            task_name=task_info["name"],
            task_description=task_info.get("description", ""),
            prior_outputs=state_snapshot.agent_outputs,
            shared_context=state_snapshot.shared_context,
            db=db,
            llm=llm,
            registry=registry,
            allowed_tools=task_info.get("allowed_tools", []),
        )

        agent_exec = AgentExecution(
            workflow_id=state_snapshot.workflow_id,
            task_id=task_info["id"],
            agent_name=agent.name,
            status="RUNNING",
            provider=llm.provider_name,
            model=llm.model_name,
        )
        db.add(agent_exec)
        db.commit()
        db.refresh(agent_exec)

        try:
            output = await agent.run_timed(ctx)
            final_task_status = (
                TaskStatus.WAITING_APPROVAL.value
                if output.needs_approval
                else (TaskStatus.COMPLETED.value if output.status != "FAILED" else TaskStatus.FAILED.value)
            )
            if db_task:
                db_task.status = final_task_status
                db_task.output_json = output.model_dump(mode="json")
                db_task.duration_ms = output.duration_ms
                if final_task_status == TaskStatus.COMPLETED.value:
                    db_task.completed_at = datetime.now(timezone.utc)
            agent_exec.status = output.status
            agent_exec.decision_summary = output.decision_summary
            agent_exec.confidence = output.confidence
            agent_exec.output_summary_json = {"evidence": output.evidence, "tool_calls": output.tool_calls}
            agent_exec.tokens_in = output.tokens_in
            agent_exec.tokens_out = output.tokens_out
            agent_exec.inference_ms = output.inference_ms
            agent_exec.duration_ms = output.duration_ms
            agent_exec.completed_at = datetime.now(timezone.utc)
            db.commit()

            emit_event(
                db,
                workflow_id=state_snapshot.workflow_id,
                event_type="agent_completed",
                agent_name=agent.name,
                task_key=task_key,
                message=f"{agent.name}: {output.decision_summary}",
                payload={"status": output.status, "confidence": output.confidence, "duration_ms": output.duration_ms},
            )
            return {"ok": output.status != "FAILED", "task_key": task_key, "output": output.model_dump(mode="json")}
        except Exception as exc:
            logger.exception("Task %s failed: %s", task_key, exc)
            agent_exec.status = "FAILED"
            agent_exec.error_message = str(exc)
            agent_exec.completed_at = datetime.now(timezone.utc)
            if db_task:
                db_task.status = TaskStatus.FAILED.value
                db_task.error_message = str(exc)
            db.commit()
            return {"ok": False, "task_key": task_key, "error": str(exc)}


async def _execute_wave_node(envelope: GraphEnvelope) -> GraphEnvelope:
    state = WorkflowState.model_validate(envelope["wf_state"])
    if _is_cancelled(state.workflow_id):
        state.workflow_status = WorkflowStatus.CANCELLED.value
        return {"wf_state": state.model_dump(mode="json"), "route": "stop"}

    limit_err = _check_limits(state)
    if limit_err:
        state.errors.append(limit_err)
        state.workflow_status = WorkflowStatus.FAILED.value
        return {"wf_state": state.model_dump(mode="json"), "route": "fail"}

    # Determine ready tasks (all dependencies COMPLETED)
    done_keys = {k for k, t in state.task_registry.items() if t["status"] == TaskStatus.COMPLETED.value}
    waiting_approval_keys = {
        k for k, t in state.task_registry.items() if t["status"] == TaskStatus.WAITING_APPROVAL.value
    }
    if waiting_approval_keys:
        return {"wf_state": state.model_dump(mode="json"), "route": "pause_approval"}

    ready = [
        t
        for t in state.task_registry.values()
        if t["status"] in (TaskStatus.PENDING.value, TaskStatus.RETRYING.value)
        and all(dep in done_keys for dep in t.get("depends_on", []))
    ]
    if not ready:
        all_done = all(t["status"] == TaskStatus.COMPLETED.value for t in state.task_registry.values())
        return {
            "wf_state": state.model_dump(mode="json"),
            "route": "finalize" if all_done else "fail",
        }

    # Execute independent ready tasks in parallel!
    state.iteration_count += 1
    results = await asyncio.gather(*[_run_single_task(t, state) for t in ready])

    hit_approval = False
    for res in results:
        tkey = res["task_key"]
        if res["ok"]:
            out = res["output"]
            state.agent_outputs[tkey] = out
            state.tool_history.extend(out.get("tool_calls", []))
            state.total_tokens_in += int(out.get("tokens_in", 0))
            state.total_tokens_out += int(out.get("tokens_out", 0))
            state.total_inference_ms += float(out.get("inference_ms", 0.0))
            if out.get("needs_approval"):
                state.task_registry[tkey]["status"] = TaskStatus.WAITING_APPROVAL.value
                aid = out.get("approval_id")
                if aid and aid not in state.pending_approvals:
                    state.pending_approvals.append(aid)
                    state.shared_context["approval_id"] = aid
                hit_approval = True
            else:
                state.task_registry[tkey]["status"] = TaskStatus.COMPLETED.value
        else:
            retries = state.retry_counters.get(tkey, 0)
            if retries < state.max_retries:
                state.retry_counters[tkey] = retries + 1
                state.task_registry[tkey]["status"] = TaskStatus.RETRYING.value
                with SessionLocal() as db:
                    emit_event(
                        db,
                        workflow_id=state.workflow_id,
                        event_type="retry_occurred",
                        task_key=tkey,
                        message=f"Retrying task '{tkey}' (attempt {retries + 1}/{state.max_retries}).",
                        payload={"error": res.get("error")},
                    )
            else:
                state.task_registry[tkey]["status"] = TaskStatus.FAILED.value
                state.errors.append(f"Task '{tkey}' failed after {retries} retries: {res.get('error')}")
                state.workflow_status = WorkflowStatus.FAILED.value
                with SessionLocal() as db:
                    save_checkpoint(db, state, "execute_wave_failed")
                return {"wf_state": state.model_dump(mode="json"), "route": "fail"}

    with SessionLocal() as db:
        wf = db.get(Workflow, state.workflow_id)
        if wf:
            wf.iteration_count = state.iteration_count
            wf.retry_count = sum(state.retry_counters.values())
            wf.total_tokens_in = state.total_tokens_in
            wf.total_tokens_out = state.total_tokens_out
            wf.total_inference_ms = state.total_inference_ms
            db.commit()
        save_checkpoint(db, state, "execute_wave_node")

    if hit_approval:
        return {"wf_state": state.model_dump(mode="json"), "route": "pause_approval"}

    all_done = all(t["status"] == TaskStatus.COMPLETED.value for t in state.task_registry.values())
    route = "finalize" if all_done else "execute"
    return {"wf_state": state.model_dump(mode="json"), "route": route}


async def _approval_gate_node(envelope: GraphEnvelope) -> GraphEnvelope:
    state = WorkflowState.model_validate(envelope["wf_state"])
    state.workflow_status = WorkflowStatus.WAITING_APPROVAL.value
    with SessionLocal() as db:
        wf = db.get(Workflow, state.workflow_id)
        if wf:
            wf.status = WorkflowStatus.WAITING_APPROVAL.value
            db.commit()
        save_checkpoint(db, state, "approval_gate_node")
        emit_event(
            db,
            workflow_id=state.workflow_id,
            event_type="workflow_paused",
            message="Workflow paused at Human-in-the-Loop approval gate. Checkpoint persisted.",
            payload={"pending_approvals": state.pending_approvals},
        )
    return {"wf_state": state.model_dump(mode="json"), "route": "stop"}


async def _finalize_node(envelope: GraphEnvelope) -> GraphEnvelope:
    state = WorkflowState.model_validate(envelope["wf_state"])
    report_out = state.agent_outputs.get("final_report", {}).get("findings", {}).get("report", {})
    if not report_out:
        # Fallback if a custom dynamic plan used a different final task key
        for out in reversed(list(state.agent_outputs.values())):
            if "report" in (out.get("findings") or {}):
                report_out = out["findings"]["report"]
                break

    state.final_result = report_out
    state.workflow_status = WorkflowStatus.COMPLETED.value
    elapsed_ms = round((time.time() - state.started_epoch) * 1000.0, 2) if state.started_epoch else 0.0

    with SessionLocal() as db:
        wf = db.get(Workflow, state.workflow_id)
        if wf:
            wf.status = WorkflowStatus.COMPLETED.value
            wf.final_result_json = report_out
            wf.completed_at = datetime.now(timezone.utc)
            wf.duration_ms = elapsed_ms
            wf.iteration_count = state.iteration_count
            wf.retry_count = sum(state.retry_counters.values())
            wf.total_tokens_in = state.total_tokens_in
            wf.total_tokens_out = state.total_tokens_out
            wf.total_inference_ms = state.total_inference_ms
            db.commit()

        save_checkpoint(db, state, "finalize_node")
        save_workflow_memory(
            db,
            organization_id=state.organization_id,
            workflow_id=state.workflow_id,
            scenario_key=state.scenario_key,
            objective=state.objective,
            summary=report_out.get("executive_summary", "Workflow completed successfully."),
            key_decisions=report_out.get("facts", [])[:5],
            metrics_snapshot=report_out.get("key_metrics", {}),
            tags=[state.scenario_key, "completed"],
        )
        emit_event(
            db,
            workflow_id=state.workflow_id,
            event_type="workflow_finished",
            message=f"Workflow completed in {elapsed_ms:.0f} ms.",
            payload={"status": "COMPLETED", "duration_ms": elapsed_ms},
        )
        record_audit_log(
            db,
            action="WORKFLOW_COMPLETED",
            entity_type="workflow",
            entity_id=state.workflow_id,
            organization_id=state.organization_id,
            workflow_id=state.workflow_id,
            actor_user_id=state.user_id,
            details={"duration_ms": elapsed_ms, "iterations": state.iteration_count},
        )

    return {"wf_state": state.model_dump(mode="json"), "route": "stop"}


async def _fail_node(envelope: GraphEnvelope) -> GraphEnvelope:
    state = WorkflowState.model_validate(envelope["wf_state"])
    state.workflow_status = WorkflowStatus.FAILED.value
    err_msg = "; ".join(state.errors) or "Workflow failed due to unrecoverable error."
    with SessionLocal() as db:
        wf = db.get(Workflow, state.workflow_id)
        if wf:
            wf.status = WorkflowStatus.FAILED.value
            wf.error_message = err_msg
            wf.completed_at = datetime.now(timezone.utc)
            db.commit()
        save_checkpoint(db, state, "fail_node")
        emit_event(
            db,
            workflow_id=state.workflow_id,
            event_type="workflow_failed",
            message=f"Workflow failed: {err_msg}",
            payload={"errors": state.errors},
        )
    return {"wf_state": state.model_dump(mode="json"), "route": "stop"}


def _route_selector(envelope: GraphEnvelope) -> str:
    return envelope.get("route", "stop")


def build_workflow_graph():
    graph = StateGraph(GraphEnvelope)
    graph.add_node("plan_node", _plan_node)
    graph.add_node("execute_wave_node", _execute_wave_node)
    graph.add_node("approval_gate_node", _approval_gate_node)
    graph.add_node("finalize_node", _finalize_node)
    graph.add_node("fail_node", _fail_node)

    graph.add_edge(START, "plan_node")
    graph.add_conditional_edges(
        "plan_node",
        _route_selector,
        {"execute": "execute_wave_node", "stop": END},
    )
    graph.add_conditional_edges(
        "execute_wave_node",
        _route_selector,
        {
            "execute": "execute_wave_node",
            "pause_approval": "approval_gate_node",
            "finalize": "finalize_node",
            "fail": "fail_node",
            "stop": END,
        },
    )
    graph.add_edge("approval_gate_node", END)
    graph.add_edge("finalize_node", END)
    graph.add_edge("fail_node", END)
    return graph.compile()


_compiled_graph = None


def get_compiled_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_workflow_graph()
    return _compiled_graph
