# Evaluation Methodology

AEGIS includes both a **32-scenario deterministic evaluation suite** (`backend/app/evaluations/scenarios.py`) and a **live local-model evaluation runner** (`python -m app.evaluations.live_eval`).

## Measured Categories (32 Scenarios)
1. **Planning Classification** (6 scenarios)
2. **DAG Parallelism & Required Stages** (4 scenarios)
3. **Tool Registry, Validation & Security** (6 scenarios)
4. **Numerical Correctness** (5 scenarios — Python `Decimal` totals, period deltas, z-score anomalies, bulk discounts, policy-weighted vendor ranking)
5. **Evidence & RAG Completeness** (4 scenarios — policy retrieval, runbook retrieval, prompt-injection defense)
6. **Security & Approval Enforcement** (4 scenarios — bcrypt, secret redaction, JSON extraction, critical telemetry)
7. **Failure Recovery & Resilience** (3 scenarios — DAG cycle resolution, long-term memory, report separation)

## Running Evaluations

```bash
cd backend
# Deterministic suite (via pytest)
.venv/bin/pytest -v

# Live local model evaluation (requires Ollama + pulled model)
.venv/bin/python -m app.evaluations.live_eval
```

All evaluation results reported by the dashboard and API are generated from real persisted `evaluation_runs` records — never fabricated.
