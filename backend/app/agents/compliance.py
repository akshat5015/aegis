"""Compliance Agent: checks policies, assesses risk, prepares proposals, and enforces HITL gates."""

from __future__ import annotations

from typing import Any

from app.agents.base import AgentOutput, AgentTaskContext, BaseAgent


class ComplianceAgent(BaseAgent):
    name = "ComplianceAgent"
    role = "Governance, Risk & Approval Gatekeeper"
    responsibilities = (
        "Reviews proposed actions against corporate policies, classifies risk level, enforces "
        "mandatory Human-in-the-Loop approval gates, and prevents unauthorized mutations."
    )
    authorized_tools = [
        "retrieve_company_policy",
        "create_action_proposal",
        "request_human_approval",
    ]

    async def execute(self, ctx: AgentTaskContext) -> AgentOutput:
        # Step B: HITL Approval Gate node
        if ctx.task_key == "hitl_approval":
            proposal = (
                ctx.prior_outputs.get("compliance_review", {})
                .get("findings", {})
                .get("proposal", {})
            )
            if not proposal:
                proposal = self._synthesize_proposal(ctx)

            res = self.call_tool(
                ctx,
                "request_human_approval",
                {
                    "action_type": proposal["action_type"],
                    "title": proposal["title"],
                    "proposed_action": proposal["parameters"],
                    "business_justification": proposal["business_justification"],
                    "supporting_evidence": proposal["supporting_evidence"],
                    "risk_level": proposal["risk_level"],
                    "expected_impact": proposal["expected_impact"],
                    "task_key": ctx.task_key,
                },
            )
            approval_id = res.data.get("approval_id")
            return AgentOutput(
                agent_name=self.name,
                task_key=ctx.task_key,
                status="WAITING_APPROVAL",
                decision_summary=f"Workflow paused pending authorized approval for: {proposal['title']}",
                confidence=0.98,
                findings={"approval_id": approval_id, "proposal": proposal, "approval_status": res.data.get("status", "PENDING")},
                evidence=[f"ApprovalRequest persisted ({approval_id}) with risk level {proposal['risk_level']}."],
                tool_calls=[{"tool": "request_human_approval", "status": res.status}],
                needs_approval=True,
                approval_id=approval_id,
            )

        # Step A: Policy Compliance Review & Proposal Generation
        policy_res = self.call_tool(
            ctx,
            "retrieve_company_policy",
            {"topic": f"{ctx.scenario_key} approval threshold compliance", "top_k": 2},
        )
        proposal_payload = self._synthesize_proposal(ctx)
        prop_res = self.call_tool(ctx, "create_action_proposal", proposal_payload)
        proposal = prop_res.data.get("proposal", proposal_payload)
        return AgentOutput(
            agent_name=self.name,
            task_key=ctx.task_key,
            decision_summary=(
                f"Policy review complete: action '{proposal['action_type']}' classified as "
                f"{proposal['risk_level']} risk — mandatory MANAGER/ADMIN human approval required."
            ),
            confidence=0.95,
            findings={
                "proposal": proposal,
                "policy_checks": policy_res.data.get("policies", []),
                "approval_required": True,
            },
            evidence=proposal_payload["supporting_evidence"],
            tool_calls=[
                {"tool": "retrieve_company_policy", "status": policy_res.status},
                {"tool": "create_action_proposal", "status": prop_res.status},
            ],
        )

    def _synthesize_proposal(self, ctx: AgentTaskContext) -> dict[str, Any]:
        if ctx.scenario_key == "procurement":
            ops = ctx.prior_outputs.get("vendor_eval", {}).get("findings", {})
            fin = ctx.prior_outputs.get("budget_check", {}).get("findings", {})
            vendor = ops.get("recommended_vendor", {})
            hw_budget = fin.get("hardware_budget", {})
            net_total = float(vendor.get("net_total", 85050.0))
            remaining = float(hw_budget.get("remaining_amount", 105800.0))
            return {
                "action_type": "create_purchase_order",
                "title": f"Create PO for 50 Laptops via {vendor.get('name', 'Vertex Enterprise Hardware')}",
                "parameters": {
                    "vendor_id": vendor.get("vendor_id"),
                    "vendor_name": vendor.get("name"),
                    "department_code": "ENG",
                    "quantity": 50,
                    "unit_price": vendor.get("unit_price", 1890.0),
                    "discount_pct": vendor.get("bulk_discount_pct", 10.0),
                    "net_total": net_total,
                    "item_description": f"50x Engineering Workstations ({vendor.get('metadata', {}).get('spec', '32GB/1TB')})",
                },
                "business_justification": (
                    f"PROC-POL-02 compliant vendor selected (APPROVED status, reliability {vendor.get('reliability_score', 0.96)}, "
                    f"{vendor.get('avg_lead_time_days', 7)}-day lead time). Net total ${net_total:,.2f} fits within "
                    f"Engineering HARDWARE budget headroom of ${remaining:,.2f}."
                ),
                "supporting_evidence": [
                    f"Selected vendor net quote: ${net_total:,.2f} (after {vendor.get('bulk_discount_pct', 10.0)}% bulk discount).",
                    f"Remaining Engineering HARDWARE budget: ${remaining:,.2f} (headroom post-PO: ${remaining - net_total:,.2f}).",
                    "Mandatory human approval triggered per PROC-POL-02 ($10,000–$150,000 PO threshold).",
                ],
                "risk_level": "MEDIUM",
                "expected_impact": f"Commits ${net_total:,.2f} of Q4 Engineering HARDWARE budget and fulfills 50-unit laptop refresh.",
            }

        if ctx.scenario_key == "incident":
            return {
                "action_type": "remediate_api_latency",
                "title": "Resize PostgreSQL Connection Pool (100 → 180) & Enforce 5s Statement Timeout",
                "parameters": {
                    "service": "postgres-primary",
                    "old_pool_size": 100,
                    "new_pool_size": 180,
                    "statement_timeout_ms": 5000,
                    "add_concurrent_index": "idx_ledger_events_org_created",
                },
                "business_justification": (
                    "Correlated telemetry shows payments-api p95 latency spiked >7x and HTTP 5xx exceeded 6% "
                    "simultaneously with postgres-primary connection pool saturation (>98%) following release v4.12.0. "
                    "Remediation follows SRE-RB-11 and SEC-STD-07 change controls."
                ),
                "supporting_evidence": [
                    "postgres-primary db_pool_utilization_pct reached 98.4% (baseline 46%).",
                    "payments-api api_p95_latency_ms spiked to 894 ms (baseline 112 ms).",
                    "slow_query_count_per_min climbed from 2 to 74 queries/min.",
                ],
                "risk_level": "HIGH",
                "expected_impact": "Simulated remediation restores p95 latency below 180 ms and pool utilization below 65%.",
            }

        # Expense investigation default -> budget reallocation from MKT surplus to INFRA OPEX
        fin = ctx.prior_outputs.get("financial_analysis", {}).get("findings", {})
        comp = fin.get("period_comparison", {})
        return {
            "action_type": "reallocate_budget",
            "title": "Reallocate $25,000 OPEX Surplus from Marketing (MKT) to Cloud Infrastructure (INFRA)",
            "parameters": {
                "from_department_code": "MKT",
                "to_department_code": "INFRA",
                "amount": 25000.0,
                "fiscal_period": "2026-12",
                "paired_controls": [
                    "Enforce off-hours dev GPU cluster auto-shutdown",
                    "Freeze discretionary contractor renewals pending audit",
                ],
            },
            "business_justification": (
                f"2026-12 OPEX rose +{comp.get('delta_pct', 21.0):.2f}% (+${comp.get('delta_amount', 95000.0):,.2f}) "
                "primarily from Cloud Infrastructure GPU bursts and Engineering contractor overrun. "
                "Marketing has ~$28,000 unspent surplus in 2026-12."
            ),
            "supporting_evidence": [
                f"2026-12 total OPEX: ${comp.get('current_total', 0.0):,.2f} vs baseline ${comp.get('baseline_total', 0.0):,.2f}.",
                "INFRA and ENG account for the vast majority of the December variance.",
                "Mandatory MANAGER/ADMIN approval required per FIN-POL-04 ($10,001–$100,000 reallocation rule).",
            ],
            "risk_level": "MEDIUM",
            "expected_impact": "Covers immediate INFRA reserve gap while preserving total company OPEX ceiling.",
        }
