# AEGIS Agent Design

Each specialized agent inherits from `BaseAgent` (`backend/app/agents/base.py`), enforces least-privilege tool access via intersection of its `authorized_tools` and the task's `allowed_tools`, and emits structured `AgentOutput` objects (never raw private chain-of-thought).

| Agent | Role | Authorized Tools |
|---|---|---|
| `PlanningAgent` | Strategic DAG Planner | `search_historical_workflows` |
| `ResearchAgent` | Policy, Runbook & RAG Researcher | `search_company_documents`, `retrieve_company_policy`, `search_historical_workflows` |
| `FinancialAnalystAgent` | Quantitative Financial Analyst (Python math) | `get_expense_records`, `get_department_budget`, `calculate_monthly_expenses`, `compare_expense_periods`, `detect_spending_anomalies` |
| `OperationsAgent` | Operations, Vendors & Approved Execution | `get_department_metrics`, `get_inventory_status`, `get_vendor_records`, `get_purchase_orders`, `get_operational_history`, `execute_approved_action`, `verify_action_execution` |
| `ComplianceAgent` | Governance, Risk & HITL Gatekeeper | `retrieve_company_policy`, `create_action_proposal`, `request_human_approval` |
| `QualityAssuranceAgent` | Numerical & Evidence Validator | `calculate_monthly_expenses`, `get_department_budget`, `get_department_metrics` |
| `ReportingAgent` | Executive Intelligence Reporter | `generate_business_report` |
