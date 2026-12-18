# AEGIS System Architecture

AEGIS is a full-stack, open-source autonomous enterprise operations platform built around three principles:

1. **Zero Paid API Dependency**: Runs end-to-end on local open-weight models (`qwen2.5:7b-instruct` via Ollama by default, Apache 2.0) or deterministic Demo Mode fixtures.
2. **Controlled Execution**: Models never execute raw Python, SQL, or shell commands. All actions pass through Pydantic-validated tools, least-privilege agent allowlists, risk classification, and human approval gates.
3. **Persistent, Observable State**: Every workflow transition, agent decision summary, tool invocation, checkpoint, and audit record is persisted to PostgreSQL (SQLite fallback supported for zero-dependency test suites).

## High-Level Architecture

```mermaid
flowchart TB
    UI["Next.js Frontend (React Flow, Recharts, Tailwind)"] -->|REST + SSE| API["FastAPI Backend + JWT RBAC"]
    API --> ORCH["LangGraph Orchestration Engine"]
    ORCH --> PLAN["PlanningAgent (Dynamic DAG)"]
    ORCH --> PAR["Parallel Execution Wave (asyncio.gather)"]
    PAR --> RES["ResearchAgent"]
    PAR --> FIN["FinancialAnalystAgent"]
    PAR --> OPS["OperationsAgent"]
    ORCH --> COMP["ComplianceAgent"]
    ORCH --> QA["QualityAssuranceAgent"]
    ORCH --> HITL["Human-in-the-Loop Gate"]
    HITL -->|Pause / Resume Checkpoint| DB[(PostgreSQL + pgvector)]
    ORCH --> REP["ReportingAgent"]
    PLAN & RES & FIN & OPS & COMP & QA & REP --> TOOLS["Central Tool Registry (18 Validated Tools)"]
    TOOLS --> DB
    PLAN & REP --> LLM["LLMProvider Abstraction"]
    LLM --> OLLAMA["Ollama (qwen2.5:7b-instruct)"]
    LLM --> HF["Transformers (Local HF)"]
    LLM --> COMPAT["Compatible Local Server (vLLM / llama.cpp)"]
    LLM --> DEMO["DemoProvider (Deterministic Fixtures)"]
    API --> REDIS[(Redis - Optional Fan-out / Cache)]
```
