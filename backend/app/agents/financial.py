"""Financial Analyst Agent: performs all arithmetic through Python financial tools."""

from __future__ import annotations

from app.agents.base import AgentOutput, AgentTaskContext, BaseAgent


class FinancialAnalystAgent(BaseAgent):
    name = "FinancialAnalystAgent"
    role = "Quantitative Financial Analyst"
    responsibilities = (
        "Queries financial records and budgets, calculates monthly totals and period deltas in Python, "
        "detects statistical spending anomalies, and reports source-backed numerical findings."
    )
    authorized_tools = [
        "get_expense_records",
        "get_department_budget",
        "calculate_monthly_expenses",
        "compare_expense_periods",
        "detect_spending_anomalies",
    ]

    async def execute(self, ctx: AgentTaskContext) -> AgentOutput:
        tool_calls = []
        evidence: list[str] = []

        if ctx.scenario_key == "procurement":
            budget_res = self.call_tool(
                ctx,
                "get_department_budget",
                {"department_code": "ENG", "fiscal_period": "2026-12", "category": "HARDWARE"},
            )
            exp_res = self.call_tool(
                ctx,
                "get_expense_records",
                {"department_code": "ENG", "period": "2026-12", "limit": 20},
            )
            tool_calls = [
                {"tool": "get_department_budget", "status": budget_res.status},
                {"tool": "get_expense_records", "status": exp_res.status},
            ]
            budgets = budget_res.data.get("budgets", [])
            hw_budget = budgets[0] if budgets else {}
            remaining = hw_budget.get("remaining_amount", 0.0)
            evidence = [
                f"ENG HARDWARE allocated budget: ${hw_budget.get('allocated_amount', 0.0):,.2f}",
                f"ENG HARDWARE already spent/committed: ${hw_budget.get('spent_amount', 0.0) + hw_budget.get('committed_amount', 0.0):,.2f}",
                f"ENG HARDWARE remaining headroom: ${remaining:,.2f}",
            ]
            return AgentOutput(
                agent_name=self.name,
                task_key=ctx.task_key,
                decision_summary=f"Verified Engineering HARDWARE budget headroom: ${remaining:,.2f} available for 2026-12.",
                confidence=0.96,
                findings={"hardware_budget": hw_budget, "recent_expenses": exp_res.data.get("records", [])[:5]},
                evidence=evidence,
                tool_calls=tool_calls,
            )

        # Expense Investigation or Incident cost impact
        monthly_res = self.call_tool(ctx, "calculate_monthly_expenses", {"cost_type": "OPEX"})
        compare_res = self.call_tool(ctx, "compare_expense_periods", {"current_period": "2026-12", "cost_type": "OPEX"})
        anomaly_res = self.call_tool(
            ctx,
            "detect_spending_anomalies",
            {"current_period": "2026-12", "variance_threshold_pct": 12.0, "cost_type": "OPEX"},
        )
        budget_res = self.call_tool(ctx, "get_department_budget", {"fiscal_period": "2026-12", "category": "OPEX"})

        tool_calls = [
            {"tool": "calculate_monthly_expenses", "status": monthly_res.status},
            {"tool": "compare_expense_periods", "status": compare_res.status},
            {"tool": "detect_spending_anomalies", "status": anomaly_res.status},
            {"tool": "get_department_budget", "status": budget_res.status},
        ]

        comp = compare_res.data
        anomalies = anomaly_res.data.get("anomalies", [])
        top_depts = comp.get("department_comparison", [])[:2]

        evidence.append(
            f"2026-12 OPEX ${comp.get('current_total', 0.0):,.2f} vs baseline ${comp.get('baseline_total', 0.0):,.2f} "
            f"(+${comp.get('delta_amount', 0.0):,.2f}, +{comp.get('delta_pct', 0.0):.2f}%)."
        )
        for d in top_depts:
            if d["delta_amount"] > 0:
                evidence.append(
                    f"{d['department_code']} drove +${d['delta_amount']:,.2f} "
                    f"(+{d['delta_pct']:.2f}%, {d['share_of_total_increase_pct']:.1f}% of total increase)."
                )
        for a in anomalies[:3]:
            evidence.append(
                f"Anomaly [{a['severity']}]: {a['department_code']} / {a['category']} ({a['vendor_name']}) "
                f"+${a['delta_amount']:,.2f} (+{a['variance_pct']:.2f}%, z={a['z_score']:.2f})."
            )

        return AgentOutput(
            agent_name=self.name,
            task_key=ctx.task_key,
            decision_summary=(
                f"Detected {len(anomalies)} spending anomalies explaining +${comp.get('delta_amount', 0.0):,.2f} "
                f"(+{comp.get('delta_pct', 0.0):.2f}%) OPEX surge in {comp.get('current_period', '2026-12')}."
            ),
            confidence=0.97,
            findings={
                "monthly_series": monthly_res.data.get("monthly_series", []),
                "period_comparison": comp,
                "anomalies": anomalies,
                "total_excess_amount": anomaly_res.data.get("total_excess_amount", 0.0),
                "opex_budgets": budget_res.data.get("budgets", []),
            },
            evidence=evidence,
            tool_calls=tool_calls,
        )
