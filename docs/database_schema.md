# Database Schema

AEGIS uses PostgreSQL 16 with `pgvector` and SQLAlchemy 2.0 + Alembic migrations. All portable column types (`JSONBType`, `VectorType(384)`) use native `JSONB` and `pgvector.Vector(384)` on PostgreSQL and clean JSON fallback on SQLite for fast isolated testing.

## Core Enterprise Tables
- `organizations` — tenant isolation boundary
- `users` — bcrypt password hashes & RBAC role (`ADMIN`, `MANAGER`, `ANALYST`)
- `departments` — cost centers & headcount
- `budgets` — allocated / committed / spent amounts per period & category
- `financial_records` — 6 months of OPEX/CAPEX line items
- `vendors` — pricing, reliability score, lead time, bulk discount, approval status
- `purchase_orders` — idempotent PO ledger linked to workflows
- `operational_metrics` — time-series telemetry for API latency & DB pool incidents

## Knowledge & Memory Tables
- `documents` — uploaded document metadata & embedding backend provenance
- `document_chunks` — chunked text with 384-dim `Vector(384)` embeddings
- `workflow_memory` — long-term completed workflow summaries & embeddings

## Orchestration & Audit Tables
- `workflows` — objective, scenario key, mode, provider/model, status, token/latency counters
- `workflow_tasks` — DAG task nodes, `wave_index`, `depends_on_json`, status, outputs
- `agent_executions` — per-agent execution metrics & decision summaries
- `tool_executions` — validated inputs/outputs, durations, idempotency keys
- `approval_requests` — HITL approval state, evidence, risk level, modification payload, verification
- `workflow_checkpoints` — versioned LangGraph state snapshots for pause/resume & recovery
- `workflow_events` — ordered event stream powering live SSE updates
- `execution_audit_logs` — immutable redacted audit log
- `evaluation_runs` — persisted evaluation suite run metrics & per-scenario results
