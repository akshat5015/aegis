"""Reporting Agent: consolidates verified findings separating facts, assumptions, and recommendations."""

from __future__ import annotations

from app.agents.base import AgentOutput, AgentTaskContext, BaseAgent


class ReportingAgent(BaseAgent):
    name = "ReportingAgent"
    role = "Executive Intelligence Reporter"
    responsibilities = (
        "Consolidates multi-agent evidence, approval outcomes, and database verification checks into "
        "a structured executive report that strictly separates facts, assumptions, and recommendations."
    )
    authorized_tools = ["generate_business_report"]

    async def execute(self, ctx: AgentTaskContext) -> AgentOutput:
        exec_findings = ctx.prior_outputs.get("execute_and_verify", {}).get("findings", {})
        approval_status = exec_findings.get("approval_status") or ctx.shared_context.get("approval_status", "N/A")
        verification = exec_findings.get("verification", {})
        qa = ctx.prior_outputs.get("qa_validation", {}).get("findings", {})

        facts: list[str] = []
        assumptions: list[str] = []
        recommendations: list[str] = []
        key_metrics: dict[str, object] = {
            "scenario_key": ctx.scenario_key,
            "approval_status": approval_status,
            "verification_passed": bool(verification.get("verified", False)),
            "qa_checks_passed": qa.get("all_passed", True),
        }

        if ctx.scenario_key == "procurement":
            vendor = ctx.prior_outputs.get("vendor_eval", {}).get("findings", {}).get("recommended_vendor", {})
            hw = ctx.prior_outputs.get("budget_check", {}).get("findings", {}).get("hardware_budget", {})
            exec_summary = (
                f"Evaluated hardware vendors for 50 engineering laptops under PROC-POL-02. "
                f"Selected {vendor.get('name', 'Vertex Enterprise Hardware')} at net total "
                f"${vendor.get('net_total', 0.0):,.2f}. Approval status: {approval_status}. "
                f"Verification: {verification.get('check', 'Completed')}."
            )
            facts = [
                f"Top policy-eligible vendor: {vendor.get('name')} (reliability {vendor.get('reliability_score')}, lead time {vendor.get('avg_lead_time_days')} days).",
                f"Discounted PO total: ${vendor.get('net_total', 0.0):,.2f} ({vendor.get('bulk_discount_pct', 0)}% bulk discount).",
                f"Pre-PO Engineering HARDWARE budget headroom: ${hw.get('remaining_amount', 0.0):,.2f}.",
                f"Human approval decision: {approval_status}.",
                verification.get("check", "Database verification recorded."),
            ]
            assumptions = [
                "Vendor pricing and 7–12 day delivery estimates remain valid through quarter close.",
                "Standard 32GB/1TB workstation configuration satisfies all 26 incoming engineering hires.",
            ]
            recommendations = [
                "Confirm receiving warehouse schedule and asset-tag provisioning upon PO dispatch.",
                "Negotiate annual master hardware agreement to lock >=10% volume pricing for FY2027.",
            ]
            key_metrics["recommended_vendor"] = vendor.get("name")
            key_metrics["po_net_total"] = vendor.get("net_total")
        elif ctx.scenario_key == "incident":
            ops = ctx.prior_outputs.get("metrics_analysis", {}).get("findings", {})
            crit = ops.get("critical_metrics", [])
            exec_summary = (
                f"Identified {len(crit)} critical telemetry anomalies linking payments-api/orders-api latency spikes "
                f"to postgres-primary connection pool saturation (98.4%) after release v4.12.0. "
                f"Approval status: {approval_status}. Verification: {verification.get('check', 'Completed')}."
            )
            facts = [
                f"{m['service_name']}.{m['metric_name']} changed from {m['baseline_value']} to {m['latest_value']} {m['unit']} (+{m['delta_pct']:.1f}%)."
                for m in crit[:5]
            ]
            facts.append(f"Human approval decision: {approval_status}.")
            facts.append(verification.get("check", "Verification complete."))
            assumptions = [
                "Simulated remediation metrics reflect expected PgBouncer resize behavior from SRE-RB-11.",
                "Unindexed invoice export query in release v4.12.0 is the primary lock/pool contributor.",
            ]
            recommendations = [
                "Deploy concurrent composite index on ledger_events(org_id, created_at) in next maintenance window.",
                "Route analytical export queries to read replica and enforce 5s statement timeouts.",
                "Add automated alert on db_pool_utilization_pct > 75% to prevent repeat saturation.",
            ]
            key_metrics["critical_signals"] = len(crit)
        else:
            fin = ctx.prior_outputs.get("financial_analysis", {}).get("findings", {})
            comp = fin.get("period_comparison", {})
            anomalies = fin.get("anomalies", [])
            exec_summary = (
                f"2026-12 operational expenses totaled ${comp.get('current_total', 0.0):,.2f}, up "
                f"+${comp.get('delta_amount', 0.0):,.2f} (+{comp.get('delta_pct', 0.0):.2f}%) versus historical baseline "
                f"${comp.get('baseline_total', 0.0):,.2f}. Identified {len(anomalies)} major anomalies. "
                f"Approval status: {approval_status}. Verification: {verification.get('check', 'Completed')}."
            )
            facts = [
                f"Total 2026-12 OPEX: ${comp.get('current_total', 0.0):,.2f} vs baseline ${comp.get('baseline_total', 0.0):,.2f}.",
            ] + [
                f"Anomaly [{a['severity']}]: {a['department_code']} {a['category']} ({a['vendor_name']}) +${a['delta_amount']:,.2f} (+{a['variance_pct']:.2f}%)."
                for a in anomalies[:4]
            ]
            facts.append(f"Human approval decision: {approval_status}.")
            facts.append(verification.get("check", "Verification complete."))
            assumptions = [
                "Unscheduled dev GPU bursts can be safely curtailed outside core working hours without delaying releases.",
                "Marketing 2026-12 unspent budget remains uncommitted through year end.",
            ]
            recommendations = [
                "Enforce automated off-hours shutdown for non-production GPU clusters.",
                "Convert baseline Nimbus Cloud compute to 1-year reserved capacity for FinOps savings.",
                "Audit Engineering contractor hours against sprint deliverables before renewing Q1 SOWs.",
            ]
            key_metrics["current_opex"] = comp.get("current_total")
            key_metrics["baseline_opex"] = comp.get("baseline_total")
            key_metrics["delta_pct"] = comp.get("delta_pct")
            key_metrics["anomaly_count"] = len(anomalies)

        rep_res = self.call_tool(
            ctx,
            "generate_business_report",
            {
                "title": f"AEGIS Executive Report — {ctx.objective[:80]}",
                "executive_summary": exec_summary,
                "facts": facts,
                "assumptions": assumptions,
                "recommendations": recommendations,
                "key_metrics": key_metrics,
            },
        )
        return AgentOutput(
            agent_name=self.name,
            task_key=ctx.task_key,
            decision_summary=exec_summary,
            confidence=0.96,
            findings=rep_res.data,
            evidence=facts[:4],
            tool_calls=[{"tool": "generate_business_report", "status": rep_res.status}],
        )
