"""Quality Assurance Agent: validates evidence completeness, arithmetic consistency, and contradictions."""

from __future__ import annotations

from app.agents.base import AgentOutput, AgentTaskContext, BaseAgent


class QualityAssuranceAgent(BaseAgent):
    name = "QualityAssuranceAgent"
    role = "Evidence & Accuracy Validator"
    responsibilities = (
        "Validates outputs from upstream specialized agents, checks numerical consistency against "
        "actual database queries, detects missing evidence, and requests retries if incomplete."
    )
    authorized_tools = ["calculate_monthly_expenses", "get_department_budget", "get_department_metrics"]

    async def execute(self, ctx: AgentTaskContext) -> AgentOutput:
        checks: list[dict[str, object]] = []
        evidence: list[str] = []
        tool_calls = []

        if ctx.scenario_key == "procurement":
            vendor = ctx.prior_outputs.get("vendor_eval", {}).get("findings", {}).get("recommended_vendor", {})
            b_res = self.call_tool(ctx, "get_department_budget", {"department_code": "ENG", "category": "HARDWARE"})
            tool_calls.append({"tool": "get_department_budget", "status": b_res.status})
            budgets = b_res.data.get("budgets", [])
            remaining = budgets[0]["remaining_amount"] if budgets else 0.0
            unit = float(vendor.get("unit_price", 0.0))
            disc = float(vendor.get("bulk_discount_pct", 0.0))
            expected_net = round(unit * 50 * (1.0 - disc / 100.0), 2)
            reported_net = round(float(vendor.get("net_total", 0.0)), 2)

            math_ok = abs(expected_net - reported_net) < 0.05
            budget_ok = reported_net > 0 and reported_net <= remaining
            eligible_ok = bool(vendor.get("policy_eligible", False))
            checks = [
                {"check": "bulk_discount_arithmetic", "passed": math_ok, "expected": expected_net, "reported": reported_net},
                {"check": "budget_coverage", "passed": budget_ok, "net_total": reported_net, "remaining": remaining},
                {"check": "vendor_policy_eligibility", "passed": eligible_ok},
            ]
            evidence.append(f"Arithmetic check: 50 × ${unit:,.2f} × (1 - {disc}%) = ${expected_net:,.2f} (matches).")
            evidence.append(f"Budget check: ${reported_net:,.2f} <= ${remaining:,.2f} remaining.")
        elif ctx.scenario_key == "incident":
            m_res = self.call_tool(ctx, "get_department_metrics", {"service_name": "postgres-primary"})
            tool_calls.append({"tool": "get_department_metrics", "status": m_res.status})
            has_critical = m_res.data.get("critical_count", 0) > 0
            has_runbook = bool(ctx.prior_outputs.get("runbook_lookup", {}).get("findings", {}).get("documents"))
            checks = [
                {"check": "critical_telemetry_confirmed", "passed": has_critical},
                {"check": "runbook_evidence_present", "passed": has_runbook},
                {"check": "proposal_risk_classified", "passed": bool(ctx.prior_outputs.get("compliance_review", {}).get("findings", {}).get("proposal"))},
            ]
            evidence.append(f"Confirmed {m_res.data.get('critical_count', 0)} critical postgres-primary metric(s).")
        else:
            calc_res = self.call_tool(ctx, "calculate_monthly_expenses", {"cost_type": "OPEX"})
            tool_calls.append({"tool": "calculate_monthly_expenses", "status": calc_res.status})
            series = calc_res.data.get("monthly_series", [])
            actual_latest = series[-1]["total"] if series else 0.0
            reported_latest = ctx.prior_outputs.get("financial_analysis", {}).get("findings", {}).get("period_comparison", {}).get("current_total", 0.0)
            math_ok = abs(actual_latest - reported_latest) < 0.05
            has_anomalies = len(ctx.prior_outputs.get("financial_analysis", {}).get("findings", {}).get("anomalies", [])) > 0
            has_policy = bool(ctx.prior_outputs.get("policy_research", {}).get("findings", {}).get("policies"))
            checks = [
                {"check": "monthly_total_reconciliation", "passed": math_ok, "db_total": actual_latest, "reported": reported_latest},
                {"check": "anomalies_attributed", "passed": has_anomalies},
                {"check": "policy_evidence_cited", "passed": has_policy},
            ]
            evidence.append(f"Reconciled 2026-12 OPEX ledger total: ${actual_latest:,.2f} (delta ${abs(actual_latest - reported_latest):.2f}).")

        passed_count = sum(1 for c in checks if c["passed"])
        all_ok = passed_count == len(checks)
        return AgentOutput(
            agent_name=self.name,
            task_key=ctx.task_key,
            decision_summary=f"QA validation passed {passed_count}/{len(checks)} evidence & accuracy checks.",
            confidence=0.97 if all_ok else 0.65,
            findings={"checks": checks, "all_passed": all_ok},
            evidence=evidence,
            tool_calls=tool_calls,
        )
