# API Documentation

Interactive OpenAPI / Swagger UI is served automatically at `http://localhost:8000/docs`.

## Endpoints (`/api/v1`)

| Method | Path | Auth / Role | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Database, Redis, LLM provider & embedding backend status |
| `POST` | `/auth/login` | Public | Authenticate and receive JWT access token |
| `POST` | `/auth/register` | Public | Self-register least-privilege `ANALYST` account |
| `GET` | `/auth/me` | Authenticated | Current user profile |
| `GET` | `/dashboard/overview` | Authenticated | Real DB-derived KPIs, agent utilization, tool breakdown |
| `GET` | `/dashboard/audit-logs` | Authenticated | Redacted immutable audit log entries |
| `GET` | `/workflows/scenarios` | Public | Built-in demonstration scenario presets |
| `GET` | `/workflows` | Authenticated | List organization workflows |
| `POST` | `/workflows` | Authenticated | Launch autonomous workflow (`run_sync` or background) |
| `GET` | `/workflows/{id}` | Authenticated | Full detail, DAG graph, tasks, tools, approvals, events, checkpoints |
| `POST` | `/workflows/{id}/cancel` | Authenticated | Cancel non-terminal workflow |
| `GET` | `/workflows/{id}/events` | Authenticated | Live Server-Sent Events (SSE) timeline stream |
| `GET` | `/approvals` | Authenticated | List pending/decided HITL approval requests |
| `POST` | `/approvals/{id}/decide` | `ADMIN` / `MANAGER` | `APPROVE`, `REJECT`, or `REQUEST_MODIFICATION` and resume checkpoint |
| `GET` | `/agents` | Authenticated | 7 specialized agents, stats, 18 tool metadata, MCP manifest |
| `GET` | `/knowledge/documents` | Authenticated | List indexed RAG documents & active embedding backend |
| `POST` | `/knowledge/upload` | Authenticated | Upload PDF/TXT/MD/DOCX to RAG pipeline |
| `DELETE` | `/knowledge/documents/{id}` | `ADMIN` / `MANAGER` | Remove document & chunks |
| `POST` | `/knowledge/search` | Authenticated | Semantic search across docs + historical workflow memory |
| `GET` | `/enterprise/summary` | Authenticated | Seeded departments, budgets, vendors, POs, record counts |
| `GET` | `/evaluations/runs` | Authenticated | Historical evaluation suite results |
| `POST` | `/evaluations/run` | Authenticated | Execute all 32 deterministic evaluation scenarios |
