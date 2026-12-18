# Workflow Orchestration Design

AEGIS uses LangGraph (`StateGraph`) backed by typed Pydantic `WorkflowState` and persistent SQLAlchemy checkpoints (`workflow_checkpoints`).

```mermaid
stateDiagram-v2
    [*] --> plan_node
    plan_node --> execute_wave_node: DAG generated
    execute_wave_node --> execute_wave_node: Next parallel wave ready
    execute_wave_node --> approval_gate_node: HITL approval required
    execute_wave_node --> finalize_node: All tasks completed
    execute_wave_node --> fail_node: Retry/limit exceeded
    approval_gate_node --> [*]: Paused & Checkpointed
    finalize_node --> [*]
    fail_node --> [*]
```

## Key Guarantees
- **Parallel Execution**: Independent tasks with satisfied dependencies run concurrently via `asyncio.gather`, each with its own isolated database session.
- **Guardrail Limits**: Enforced on every wave (`WORKFLOW_MAX_RETRIES`, `WORKFLOW_MAX_ITERATIONS`, `WORKFLOW_MAX_DURATION_SECONDS`, `WORKFLOW_MAX_MODEL_CALLS`).
- **Pause & Resume**: When `ComplianceAgent` reaches `hitl_approval`, the workflow persists a `workflow_checkpoints` snapshot and transitions to `WAITING_APPROVAL`. Human decisions via `/api/v1/approvals/{id}/decide` reload the exact checkpoint, inject the decision, reset the execution timer so human think-time never triggers timeouts, and resume downstream execution & verification.
- **Rejection Safety**: Rejected actions NEVER invoke `execute_approved_action` and downstream verification explicitly asserts no database mutation occurred.
