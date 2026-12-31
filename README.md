# AEGIS – Autonomous Enterprise Intelligence & Operations System

An open-source autonomous enterprise operations platform powered by locally hosted open-weight LLMs and stateful multi-agent orchestration.

> **Open-Source AI Only** — AEGIS requires **no paid LLM API keys**, **no cloud inference subscriptions**, and **no proprietary embedding APIs**. Everything runs locally using Apache 2.0 open-weight models (`qwen2.5:7b-instruct` via Ollama and `sentence-transformers/all-MiniLM-L6-v2`) or in deterministic **Demo Mode** with zero model downloads.

---

## 1. Overview & Problem Statement

Enterprise operations workflows—expense investigations, hardware procurement, and production incident triage—require coordinating multiple domains, validating numerical evidence, applying corporate policies, obtaining human sign-off for sensitive mutations, and verifying database state afterward.

Most LLM demos stop at single-turn chat interfaces. **AEGIS** is engineered as a stateful autonomous operations engine: it accepts natural-language business objectives, dynamically generates a dependency-aware execution DAG, dispatches specialized agents in parallel, executes controlled Pydantic-validated tools, pauses at persisted Human-in-the-Loop (HITL) approval gates, resumes exact checkpoints after sign-off, verifies resulting database state, and emits structured executive reports separating facts, assumptions, and recommendations.

---

## 2. Core Capabilities

- **Modular Open-Weight LLM Architecture**: `LLMProvider` abstraction supporting `OllamaProvider` (default), `TransformersProvider` (local Hugging Face), `CompatibleLocalProvider` (vLLM / llama.cpp / LM Studio), and deterministic `DemoProvider`.
- **Dynamic LangGraph Orchestration**: Typed Pydantic `WorkflowState`, dependency-aware parallel wave execution (`asyncio.gather`), bounded retries, configurable iteration/duration/model-call limits, cancellation, and versioned SQLAlchemy/PostgreSQL checkpoint persistence.
- **7 Specialized Agents**: `PlanningAgent`, `ResearchAgent`, `FinancialAnalystAgent` (all arithmetic in Python), `OperationsAgent`, `ComplianceAgent`, `QualityAssuranceAgent`, and `ReportingAgent`—each with explicit least-privilege tool allowlists.
- **Controlled Tool Execution Registry (18 Tools)**: Pydantic v2 validation, permission checks, execution timing, idempotency keys for mutating actions, audit logging, and optional MCP-compatible manifest export. Models never execute arbitrary SQL, Python, or shell commands.
- **Human-in-the-Loop (HITL) Approval Gates**: Sensitive mutations (PO creation, budget reallocation, production remediation) pause at a persisted `ApprovalRequest` node. Authorized `MANAGER` / `ADMIN` users can `APPROVE`, `REJECT`, or `REQUEST_MODIFICATION`. Rejected actions never execute and post-action verification confirms ledger state.
- **Memory & Local RAG**: Short-term workflow memory, long-term `workflow_memory`, and document ingestion (PDF, TXT, Markdown, DOCX) with local embeddings and `pgvector` similarity retrieval. Retrieved documents are explicitly tagged as untrusted data.
- **Real-Time Observability**: Ordered persisted `workflow_events` streamed live over Server-Sent Events (SSE), redacted structured logging, and empirical analytics derived directly from database records.
- **Enterprise Frontend**: Next.js 15, React 19, TypeScript, Tailwind CSS, React Flow execution graph visualizer, and Recharts analytics dashboards.
- **Evaluation Framework**: 32 deterministic evaluation scenarios + live local-model evaluation runner (`python -m app.evaluations.live_eval`).

---

## 3. System Architecture

```mermaid
flowchart TB
    UI["Next.js 15 Frontend (React Flow · Recharts · Tailwind)"] -->|REST + SSE| API["FastAPI Backend + JWT RBAC"]
    API --> ORCH["LangGraph Orchestration Engine"]
    ORCH --> PLAN["PlanningAgent (Dynamic DAG)"]
    ORCH --> WAVE["Parallel Wave Execution (asyncio.gather)"]
    WAVE --> FIN["FinancialAnalystAgent"]
    WAVE --> OPS["OperationsAgent"]
    WAVE --> RES["ResearchAgent"]
    ORCH --> COMP["ComplianceAgent"]
    ORCH --> QA["QualityAssuranceAgent"]
    ORCH --> HITL["Human Approval Gate (Pause / Resume)"]
    HITL --> EXEC["Idempotent Execution + DB Verification"]
    EXEC --> REP["ReportingAgent"]
    PLAN & FIN & OPS & RES & COMP & QA & REP --> REG["Central Tool Registry (18 Validated Tools)"]
    REG --> DB[("PostgreSQL 16 + pgvector")]
    HITL -.->|Versioned Checkpoints| DB
    ORCH --> LLM["LLMProvider Abstraction"]
    LLM --> OLLAMA["Ollama (qwen2.5:7b-instruct)"]
    LLM --> HF["Hugging Face Transformers"]
    LLM --> COMPAT["Compatible Local Server (vLLM / llama.cpp)"]
    LLM --> DEMO["DemoProvider (Deterministic Fixtures)"]
    API --> REDIS[("Redis 7 (Optional)")]
```

---

## 4. Workflow Lifecycle

```mermaid
sequenceDiagram
    participant U as User / Manager
    participant UI as Next.js Command Center
    participant API as FastAPI + LangGraph
    participant AG as Specialized Agents
    participant DB as PostgreSQL + pgvector

    U->>UI: Submit business objective
    UI->>API: POST /api/v1/workflows
    API->>AG: PlanningAgent builds DAG
    API->>DB: Persist tasks + checkpoint
    par Parallel Wave 0
        AG->>DB: FinancialAnalystAgent (Python math)
        AG->>DB: OperationsAgent (vendors/metrics)
        AG->>DB: ResearchAgent (RAG policies/runbooks)
    end
    AG->>AG: ComplianceAgent + QualityAssuranceAgent
    API->>DB: Persist ApprovalRequest + checkpoint (WAITING_APPROVAL)
    UI-->>U: Live graph & approval banner via SSE
    U->>UI: Approve / Reject with audit notes
    UI->>API: POST /api/v1/approvals/{id}/decide
    API->>DB: Reload exact checkpoint & resume
    alt Approved
        AG->>DB: Execute idempotently & verify state
    else Rejected
        AG->>DB: Confirm zero mutation occurred
    end
    AG->>DB: ReportingAgent saves final report + memory
```

---

## 5. Screenshots

> Run the application locally (`./scripts/run_backend.sh` and `./scripts/run_frontend.sh`) to capture screenshots from your live instance across Overview, Command Center (React Flow DAG), Approval Center, Agent Observatory, Knowledge Base, and Analytics & Evaluations. No mock or fabricated screenshots are committed.

---

## 6. Open-Source Model Information & Licensing

| Component | Default Model / Package | Verified License | Notes |
|---|---|---|---|
| **Primary Local LLM** | `Qwen/Qwen2.5-7B-Instruct` (Ollama tag: `qwen2.5:7b-instruct`) | **Apache 2.0** | Commercial use, modification & redistribution permitted. Note: within Qwen2.5, **3B** and **72B** variants use a separate custom Qwen License—verify individual model tags before changing. |
| **Local Embeddings** | `sentence-transformers/all-MiniLM-L6-v2` | **Apache 2.0** | 384-dim vectors generated locally. Transparently falls back to `local-feature-hash-384` if optional `requirements-local-ai.txt` is not installed. |
| **Application Code** | AEGIS | **MIT License** | See [LICENSE](LICENSE). |

See [docs/llm_setup.md](docs/llm_setup.md) for Ollama, Transformers, and vLLM/llama.cpp configuration.

---

## 7. Quick Start (Local Development)

### Prerequisites
- Python **3.12+** (tested on Python 3.13)
- Node.js **20+** & npm
- Docker & Docker Compose (for PostgreSQL + `pgvector` and Redis)
- Optional: [Ollama](https://ollama.com) for live local LLM inference

### 1. Clone & Configure Environment
```bash
git clone https://github.com/akshat5015/aegis.git
cd aegis
cp .env.example .env
```

### 2. Install Dependencies
```bash
./scripts/setup.sh
```
*(Or manually: install `backend/requirements.txt` in `backend/.venv`, and run `npm install` inside `frontend/`.)*

### 3. Start PostgreSQL (`pgvector`) & Redis
```bash
docker compose -f infrastructure/docker-compose.yml up -d postgres redis
```

### 4. Optional: Pull Local Open-Weight LLM (Ollama)
```bash
ollama pull qwen2.5:7b-instruct
```
Set `AEGIS_MODE=local` in `.env` to run against your local Ollama model. Leave `AEGIS_MODE=demo` to run instantaneously without downloading model weights.

### 5. Run Migrations, Seed Data & Start Backend
```bash
./scripts/run_backend.sh
```
*Backend runs on `http://localhost:8000` (Swagger docs at `http://localhost:8000/docs`). On first startup, the realistic fictional **Helios Systems Corp** dataset (5 departments, 6 months of financials, 5 hardware vendors, API latency incident telemetry, 5 policies/runbooks, and 3 RBAC demo users) seeds idempotently.*

### 6. Start Frontend
```bash
./scripts/run_frontend.sh
```
*Frontend runs on `http://localhost:3000`.*

### Running Without a GPU (CPU-Only)
- **Demo Mode (`AEGIS_MODE=demo`)**: runs in milliseconds on any CPU.
- **Local Ollama Mode (`AEGIS_MODE=local`)**: Ollama runs quantized `qwen2.5:7b-instruct` (~4.7 GB RAM). Expect slower generation (several seconds per planning step) on CPU-only machines; consider `qwen2.5:1.5b-instruct` (Apache 2.0) for lighter hardware.

### Quick Zero-Dependency Demo (SQLite Mode)
If PostgreSQL is not available locally, set `DATABASE_URL=sqlite:///./aegis_local.db`, `REDIS_ENABLED=false`, and `AEGIS_MODE=demo` in `.env`. All workflows, tool calls, Python calculations, approvals, RAG retrieval, and evaluations remain fully functional.

---

## 8. Development Demo Accounts

| Role | Email | Password | Capabilities |
|---|---|---|---|
| **ADMIN** | `admin@aegis.local` | `AegisAdmin!2026` | Full access, approve/reject, delete documents |
| **MANAGER** | `manager@aegis.local` | `AegisManager!2026` | Launch workflows, approve/reject/modify HITL actions |
| **ANALYST** | `analyst@aegis.local` | `AegisAnalyst!2026` | Launch workflows, inspect traces, search RAG (cannot approve) |

> **Security:** Override demo credentials and set a cryptographically strong `JWT_SECRET_KEY` before exposing any deployment beyond localhost.

---

## 9. Demonstration Workflows

1. **Expense Anomaly Investigation** — Analyzes 6 months of real seeded OPEX records, detects the >20% December spike driven by `INFRA` GPU bursts & `ENG` contractors, retrieves `FIN-POL-04`, proposes a budget reallocation, pauses for approval, executes & verifies ledger update.
2. **Autonomous Procurement (50 Laptops)** — Evaluates 5 hardware vendors under `PROC-POL-02` weighted scoring, verifies Engineering `HARDWARE` budget headroom, pauses for approval, creates an idempotent `PurchaseOrder` and updates committed budget if approved (or verifies zero PO created if rejected).
3. **Operational Incident Investigation** — Correlates `payments-api`/`orders-api` latency spikes & HTTP 5xx errors with `postgres-primary` pool saturation (98.4%), retrieves `SRE-RB-11`, pauses for high-risk approval, applies simulated remediation, and verifies recovered latency targets.

---

## 10. Full Docker Compose Stack

```bash
docker compose -f infrastructure/docker-compose.yml up --build
```

Services:
- `postgres` (`pgvector/pgvector:pg16`, port `5432`)
- `redis` (`redis:7-alpine`, port `6379`)
- `backend` (FastAPI + Alembic migrations, port `8000`)
- `frontend` (Next.js standalone production build, port `3000`)

---

## 11. Testing & Evaluation

```bash
# Backend integration, RBAC, E2E workflows, RAG, recovery & 32-scenario eval suite
cd backend
.venv/bin/pytest -v

# Frontend TypeScript check & production build
cd ../frontend
npx tsc --noEmit
npm run build

# Optional live local-model evaluation (requires Ollama running)
cd ../backend
.venv/bin/python -m app.evaluations.live_eval
```

Verified local results recorded in [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md).

---

## 12. Documentation Index

- [System Architecture](docs/architecture.md)
- [Agent Design](docs/agent_design.md)
- [Workflow Orchestration](docs/workflow_design.md)
- [Database Schema](docs/database_schema.md)
- [Open-Weight LLM Setup & Licensing](docs/llm_setup.md)
- [API Documentation](docs/api_documentation.md)
- [Evaluation Methodology](docs/evaluation.md)

---

## 13. Security & Known Limitations

- **No arbitrary code execution**: LLM output is strictly parsed into validated Pydantic schemas and dispatched only through allowlisted tools.
- **Untrusted RAG boundary**: Retrieved document chunks are tagged `UNTRUSTED_ENTERPRISE_DATA`, and common prompt-injection phrases are flagged.
- **Redacted audit trail**: Passwords, bearer tokens, secrets, and API keys are redacted prior to logging or event persistence.
- **Known limitations**:
  - Live local model inference speed and structured JSON reliability depend on hardware and chosen model size; `PlanningAgent` includes a validated fallback template if a smaller local model emits malformed JSON.
  - Docker Compose and Ollama live execution were not executed directly inside the sandboxed build environment where Docker/Ollama daemons were unavailable; verify them on your host machine.
  - In-memory SSE broker is active when Redis is disabled (multi-worker deployments should configure Redis pub/sub).
  - Enterprise actions (PO ledger updates, budget reallocation, latency remediation) are simulated safely inside AEGIS's database rather than connected to live external ERPs.
  - AEGIS is an independent open-source engineering project and makes no claim of external security certification or production enterprise deployment.

---

## 14. Roadmap

- Redis-backed multi-worker SSE event fan-out
- Dedicated `pgvector` HNSW index migration & native SQL cosine ordering at scale
- Full Playwright browser E2E suite in CI
- Expanded MCP server adapter exposing AEGIS read-only tools externally

## 15. Contributing

Contributions are welcome via standard pull requests. Please ensure `pytest -v`, `npx tsc --noEmit`, and `npm run build` pass before submitting changes.

## 16. License

Released under the [MIT License](LICENSE).
