"""Deterministic Demo Mode LLM provider.

Only planning and narrative formatting are substituted with deterministic fixtures.
All database queries, Python calculations, tool invocations, workflow transitions,
HITL approvals, and audit logs execute against real backend services and data.
"""

from __future__ import annotations

import json
import time
from typing import Any

from app.providers.base import LLMProvider, LLMRequest, LLMResponse


def classify_objective(objective: str) -> str:
    text = objective.lower()
    if any(k in text for k in ("latency", "incident", "outage", "api ", "error rate", "database", "timeout", "spike")):
        return "incident"
    if any(k in text for k in ("expense", "spending", "opex", "overrun", "financial")):
        return "expense_investigation"
    if any(k in text for k in ("laptop", "procure", "purchase order", "quotation", "workstation", "buy ")):
        return "procurement"
    if any(k in text for k in ("vendor", "budget", "cost")):
        return "expense_investigation"
    return "general_operations"


class DemoProvider(LLMProvider):
    provider_name = "demo"
    model_name = "deterministic-fixture"
    is_demo = True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        start = time.perf_counter()
        hint = request.task_hint or "generic"
        ctx = request.context or {}
        objective = ctx.get("objective") or (request.messages[-1].content if request.messages else "")
        scenario = ctx.get("scenario_key") or classify_objective(objective)

        if hint == "plan":
            payload = self._build_plan_fixture(scenario, objective)
            content = json.dumps(payload)
        elif hint == "agent_summary":
            content = json.dumps(self._build_agent_summary(ctx))
        elif hint == "report":
            content = json.dumps(self._build_report_fixture(scenario, ctx))
        else:
            content = json.dumps(
                {
                    "summary": f"Deterministic Demo Mode output for task '{hint}'.",
                    "scenario": scenario,
                    "confidence": 0.92,
                }
            )

        elapsed_ms = (time.perf_counter() - start) * 1000.0 + 1.2
        tokens_in = sum(len(m.content) for m in request.messages) // 4
        tokens_out = max(len(content) // 4, 1)
        return LLMResponse(
            content=content,
            provider=self.provider_name,
            model=self.model_name,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            inference_ms=round(elapsed_ms, 2),
            is_demo=True,
            raw_metadata={"scenario": scenario, "task_hint": hint},
        )

    def _build_plan_fixture(self, scenario: str, objective: str) -> dict[str, Any]:
        if scenario == "procurement":
            return {
                "scenario_key": "procurement",
                "title": "Autonomous Hardware Procurement – Engineering Laptops",
                "rationale": (
                    "Decomposed procurement objective into parallel vendor/budget/policy discovery, "
                    "followed by compliance review, QA verification, human-approved PO creation, and state verification."
                ),
                "tasks": [
                    {
                        "task_key": "vendor_eval",
                        "name": "Evaluate Approved Laptop Vendors",
                        "description": "Retrieve vendor catalog, pricing, bulk discounts, warranties, and reliability scores.",
                        "agent_name": "OperationsAgent",
                        "depends_on": [],
                        "allowed_tools": ["get_vendor_records", "get_inventory_status", "get_purchase_orders"],
                        "node_type": "agent",
                    },
                    {
                        "task_key": "budget_check",
                        "name": "Verify Department Budget Availability",
                        "description": "Check Engineering capital and hardware budget headroom for 50 laptops.",
                        "agent_name": "FinancialAnalystAgent",
                        "depends_on": [],
                        "allowed_tools": ["get_department_budget", "get_expense_records"],
                        "node_type": "agent",
                    },
                    {
                        "task_key": "policy_lookup",
                        "name": "Retrieve Procurement Policies & History",
                        "description": "Search enterprise procurement thresholds, approval rules, and prior procurement workflows.",
                        "agent_name": "ResearchAgent",
                        "depends_on": [],
                        "allowed_tools": ["retrieve_company_policy", "search_company_documents", "search_historical_workflows"],
                        "node_type": "agent",
                    },
                    {
                        "task_key": "compliance_review",
                        "name": "Compliance & Risk Review",
                        "description": "Validate selected vendor quote against procurement policy thresholds and prepare action proposal.",
                        "agent_name": "ComplianceAgent",
                        "depends_on": ["vendor_eval", "budget_check", "policy_lookup"],
                        "allowed_tools": ["retrieve_company_policy", "create_action_proposal"],
                        "node_type": "agent",
                    },
                    {
                        "task_key": "qa_validation",
                        "name": "Validate Numerical Evidence & Completeness",
                        "description": "Verify unit price arithmetic, bulk discount math, budget coverage, and policy compliance.",
                        "agent_name": "QualityAssuranceAgent",
                        "depends_on": ["compliance_review"],
                        "allowed_tools": ["get_department_budget"],
                        "node_type": "verification",
                    },
                    {
                        "task_key": "hitl_approval",
                        "name": "Executive Purchase Order Approval",
                        "description": "Pause execution for authorized human approval before creating the purchase order.",
                        "agent_name": "ComplianceAgent",
                        "depends_on": ["qa_validation"],
                        "allowed_tools": ["request_human_approval"],
                        "node_type": "approval",
                    },
                    {
                        "task_key": "execute_and_verify",
                        "name": "Execute Approved PO & Verify DB State",
                        "description": "Create purchase order idempotently if approved, update committed budget, and verify records.",
                        "agent_name": "OperationsAgent",
                        "depends_on": ["hitl_approval"],
                        "allowed_tools": ["execute_approved_action", "verify_action_execution"],
                        "node_type": "verification",
                    },
                    {
                        "task_key": "final_report",
                        "name": "Generate Procurement Executive Report",
                        "description": "Synthesize vendor comparison, budget impact, approval decision, and verification proof.",
                        "agent_name": "ReportingAgent",
                        "depends_on": ["execute_and_verify"],
                        "allowed_tools": ["generate_business_report"],
                        "node_type": "report",
                    },
                ],
            }

        if scenario == "incident":
            return {
                "scenario_key": "incident",
                "title": "Operational Incident Investigation – API Latency Spike",
                "rationale": (
                    "Parallel collection of live operational telemetry and incident runbooks, followed by "
                    "root-cause correlation, risk assessment, QA validation, approval-gated remediation, and verification."
                ),
                "tasks": [
                    {
                        "task_key": "metrics_analysis",
                        "name": "Retrieve API & Database Telemetry",
                        "description": "Inspect latency, error rates, DB pool saturation, and CPU/memory metrics across services.",
                        "agent_name": "OperationsAgent",
                        "depends_on": [],
                        "allowed_tools": ["get_department_metrics", "get_operational_history"],
                        "node_type": "agent",
                    },
                    {
                        "task_key": "runbook_lookup",
                        "name": "Retrieve Incident Runbooks & Past Cases",
                        "description": "Search internal SRE runbooks and historical incident resolutions.",
                        "agent_name": "ResearchAgent",
                        "depends_on": [],
                        "allowed_tools": ["search_company_documents", "retrieve_company_policy", "search_historical_workflows"],
                        "node_type": "agent",
                    },
                    {
                        "task_key": "cost_impact",
                        "name": "Assess Cloud & SLA Cost Exposure",
                        "description": "Check recent infrastructure spending patterns to correlate autoscaling or DB tier limits.",
                        "agent_name": "FinancialAnalystAgent",
                        "depends_on": [],
                        "allowed_tools": ["get_expense_records", "get_department_budget"],
                        "node_type": "agent",
                    },
                    {
                        "task_key": "compliance_review",
                        "name": "Change Risk & Remediation Proposal",
                        "description": "Review production change controls and propose pool expansion + query timeout remediation.",
                        "agent_name": "ComplianceAgent",
                        "depends_on": ["metrics_analysis", "runbook_lookup", "cost_impact"],
                        "allowed_tools": ["retrieve_company_policy", "create_action_proposal"],
                        "node_type": "agent",
                    },
                    {
                        "task_key": "qa_validation",
                        "name": "Validate Root Cause Evidence",
                        "description": "Cross-check correlated telemetry signals, baseline deltas, and runbook alignment.",
                        "agent_name": "QualityAssuranceAgent",
                        "depends_on": ["compliance_review"],
                        "allowed_tools": ["get_department_metrics"],
                        "node_type": "verification",
                    },
                    {
                        "task_key": "hitl_approval",
                        "name": "Approve Production Remediation",
                        "description": "Request Manager/Admin approval before executing simulated database pool remediation.",
                        "agent_name": "ComplianceAgent",
                        "depends_on": ["qa_validation"],
                        "allowed_tools": ["request_human_approval"],
                        "node_type": "approval",
                    },
                    {
                        "task_key": "execute_and_verify",
                        "name": "Apply Remediation & Verify Metrics",
                        "description": "Record simulated remediation action and verify recovered latency/pool metrics.",
                        "agent_name": "OperationsAgent",
                        "depends_on": ["hitl_approval"],
                        "allowed_tools": ["execute_approved_action", "verify_action_execution"],
                        "node_type": "verification",
                    },
                    {
                        "task_key": "final_report",
                        "name": "Generate Incident Postmortem Report",
                        "description": "Produce timeline, confirmed root cause, remediation verification, and preventive actions.",
                        "agent_name": "ReportingAgent",
                        "depends_on": ["execute_and_verify"],
                        "allowed_tools": ["generate_business_report"],
                        "node_type": "report",
                    },
                ],
            }

        # Default: expense_investigation (also handles general_operations with financial + ops coverage)
        return {
            "scenario_key": "expense_investigation" if scenario == "expense_investigation" else "general_operations",
            "title": (
                "Operational Expense Anomaly Investigation"
                if scenario == "expense_investigation"
                else f"Autonomous Investigation: {objective[:72]}"
            ),
            "rationale": (
                "Parallel retrieval of financial records, department operations, and corporate policies, "
                "followed by statistical anomaly validation, compliance proposal, human approval gate, and report."
            ),
            "tasks": [
                {
                    "task_key": "financial_analysis",
                    "name": "Analyze Monthly Expenses & Anomalies",
                    "description": "Calculate monthly OPEX totals, compare prior periods, and detect departmental anomalies.",
                    "agent_name": "FinancialAnalystAgent",
                    "depends_on": [],
                    "allowed_tools": [
                        "get_expense_records",
                        "calculate_monthly_expenses",
                        "compare_expense_periods",
                        "detect_spending_anomalies",
                        "get_department_budget",
                    ],
                    "node_type": "agent",
                },
                {
                    "task_key": "ops_context",
                    "name": "Correlate Operational & Vendor Context",
                    "description": "Inspect vendor records, recent purchase orders, and departmental operational metrics.",
                    "agent_name": "OperationsAgent",
                    "depends_on": [],
                    "allowed_tools": ["get_department_metrics", "get_vendor_records", "get_purchase_orders"],
                    "node_type": "agent",
                },
                {
                    "task_key": "policy_research",
                    "name": "Retrieve Expense & Budget Policies",
                    "description": "Search internal spending controls, reallocation policies, and historical investigations.",
                    "agent_name": "ResearchAgent",
                    "depends_on": [],
                    "allowed_tools": ["retrieve_company_policy", "search_company_documents", "search_historical_workflows"],
                    "node_type": "agent",
                },
                {
                    "task_key": "compliance_review",
                    "name": "Compliance Review & Budget Proposal",
                    "description": "Evaluate policy compliance and prepare a corrective budget reallocation proposal.",
                    "agent_name": "ComplianceAgent",
                    "depends_on": ["financial_analysis", "ops_context", "policy_research"],
                    "allowed_tools": ["retrieve_company_policy", "create_action_proposal"],
                    "node_type": "agent",
                },
                {
                    "task_key": "qa_validation",
                    "name": "Validate Numerical Evidence & Findings",
                    "description": "Cross-check totals, percentage changes, anomaly attribution, and recommendation evidence.",
                    "agent_name": "QualityAssuranceAgent",
                    "depends_on": ["compliance_review"],
                    "allowed_tools": ["calculate_monthly_expenses"],
                    "node_type": "verification",
                },
                {
                    "task_key": "hitl_approval",
                    "name": "Approve Corrective Budget Action",
                    "description": "Pause workflow for authorized approval of the recommended budget reallocation.",
                    "agent_name": "ComplianceAgent",
                    "depends_on": ["qa_validation"],
                    "allowed_tools": ["request_human_approval"],
                    "node_type": "approval",
                },
                {
                    "task_key": "execute_and_verify",
                    "name": "Execute Approved Reallocation & Verify",
                    "description": "Apply approved budget adjustment idempotently and verify updated ledger state.",
                    "agent_name": "OperationsAgent",
                    "depends_on": ["hitl_approval"],
                    "allowed_tools": ["execute_approved_action", "verify_action_execution"],
                    "node_type": "verification",
                },
                {
                    "task_key": "final_report",
                    "name": "Generate Executive Investigation Report",
                    "description": "Compile facts, evidence, assumptions, approved actions, and recommendations.",
                    "agent_name": "ReportingAgent",
                    "depends_on": ["execute_and_verify"],
                    "allowed_tools": ["generate_business_report"],
                    "node_type": "report",
                },
            ],
        }

    def _build_agent_summary(self, ctx: dict[str, Any]) -> dict[str, Any]:
        return {
            "decision_summary": ctx.get("default_summary", "Completed structured domain analysis using verified tools."),
            "confidence": float(ctx.get("confidence", 0.91)),
        }

    def _build_report_fixture(self, scenario: str, ctx: dict[str, Any]) -> dict[str, Any]:
        return {
            "executive_summary": ctx.get("executive_summary", f"Completed autonomous {scenario} workflow."),
            "facts": ctx.get("facts", []),
            "assumptions": ctx.get("assumptions", []),
            "recommendations": ctx.get("recommendations", []),
        }

    async def health_check(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "status": "ok",
            "configured_model": self.model_name,
            "is_demo": True,
            "note": (
                "Demo Mode uses deterministic fixtures for LLM planning/text generation only. "
                "Database queries, Python calculations, tool dispatch, approvals, and audit logs are real."
            ),
        }
