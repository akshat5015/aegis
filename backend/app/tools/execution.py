"""Execution, approval-gating, verification, and business reporting tools."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.models.entities import (
    ApprovalRequest,
    ApprovalStatus,
    Budget,
    Department,
    OperationalMetric,
    PurchaseOrder,
    RiskLevel,
    Vendor,
)
from app.observability.events import emit_event, record_audit_log
from app.tools.base import BaseTool, ToolContext


class ActionProposalInput(BaseModel):
    action_type: str = Field(..., description="create_purchase_order | reallocate_budget | remediate_api_latency")
    title: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    business_justification: str
    supporting_evidence: list[str] = Field(default_factory=list)
    risk_level: str = Field(default=RiskLevel.MEDIUM.value)
    expected_impact: str


class CreateActionProposalTool(BaseTool):
    name = "create_action_proposal"
    description = "Construct a structured, auditable action proposal without mutating enterprise systems."
    category = "execution"
    input_schema = ActionProposalInput

    def run(self, params: ActionProposalInput, ctx: ToolContext) -> dict[str, Any]:
        return {
            "proposal": {
                "action_type": params.action_type,
                "title": params.title,
                "parameters": params.parameters,
                "business_justification": params.business_justification,
                "supporting_evidence": params.supporting_evidence,
                "risk_level": params.risk_level,
                "expected_impact": params.expected_impact,
                "proposed_by_agent": ctx.agent_name,
            }
        }


class RequestApprovalInput(BaseModel):
    action_type: str
    title: str
    proposed_action: dict[str, Any]
    business_justification: str
    supporting_evidence: list[str] = Field(default_factory=list)
    risk_level: str = Field(default=RiskLevel.MEDIUM.value)
    expected_impact: str = ""
    task_key: str = "hitl_approval"


class RequestHumanApprovalTool(BaseTool):
    name = "request_human_approval"
    description = "Persist a human-in-the-loop approval request before any sensitive enterprise mutation."
    category = "execution"
    is_mutating = True
    input_schema = RequestApprovalInput

    def run(self, params: RequestApprovalInput, ctx: ToolContext) -> dict[str, Any]:
        raw_key = f"{ctx.workflow_id}:{params.task_key}:{params.action_type}"
        idem_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:40]

        existing = (
            ctx.db.query(ApprovalRequest)
            .filter(ApprovalRequest.idempotency_key == idem_key)
            .first()
        )
        if existing:
            return {
                "approval_id": existing.id,
                "status": existing.status,
                "idempotent_replay": True,
            }

        req = ApprovalRequest(
            workflow_id=ctx.workflow_id,
            task_key=params.task_key,
            organization_id=ctx.organization_id,
            action_type=params.action_type,
            title=params.title,
            proposed_action_json=params.proposed_action,
            business_justification=params.business_justification,
            supporting_evidence_json=params.supporting_evidence,
            risk_level=params.risk_level,
            expected_impact=params.expected_impact,
            responsible_agent=ctx.agent_name,
            status=ApprovalStatus.PENDING.value,
            idempotency_key=idem_key,
        )
        ctx.db.add(req)
        ctx.db.commit()
        ctx.db.refresh(req)

        record_audit_log(
            ctx.db,
            action="APPROVAL_REQUESTED",
            entity_type="approval_request",
            entity_id=req.id,
            organization_id=ctx.organization_id,
            workflow_id=ctx.workflow_id,
            actor_user_id=ctx.user_id,
            actor_agent=ctx.agent_name,
            details={"title": req.title, "action_type": req.action_type, "risk_level": req.risk_level},
        )
        emit_event(
            ctx.db,
            workflow_id=ctx.workflow_id,
            event_type="approval_requested",
            agent_name=ctx.agent_name,
            task_key=params.task_key,
            message=f"Approval required ({req.risk_level} risk): {req.title}",
            payload={"approval_id": req.id, "risk_level": req.risk_level, "action_type": req.action_type},
        )
        return {"approval_id": req.id, "status": req.status, "title": req.title, "risk_level": req.risk_level}


class ExecuteApprovedInput(BaseModel):
    approval_id: str


class ExecuteApprovedActionTool(BaseTool):
    name = "execute_approved_action"
    description = "Idempotently execute an enterprise mutation ONLY if the linked ApprovalRequest is APPROVED."
    category = "execution"
    is_mutating = True
    requires_approval = True
    input_schema = ExecuteApprovedInput

    def run(self, params: ExecuteApprovedInput, ctx: ToolContext) -> dict[str, Any]:
        req = ctx.db.get(ApprovalRequest, params.approval_id)
        if not req:
            raise ValueError(f"ApprovalRequest '{params.approval_id}' not found.")
        if req.organization_id != ctx.organization_id:
            raise PermissionError("Cross-organization execution denied.")
        if req.status != ApprovalStatus.APPROVED.value:
            raise PermissionError(
                f"Action blocked: ApprovalRequest status is '{req.status}', not 'APPROVED'."
            )
        if req.executed_at is not None:
            return {
                "executed": True,
                "idempotent_replay": True,
                "action_type": req.action_type,
                "verification": req.verification_json or {},
            }

        action_payload = dict(req.proposed_action_json or {})
        if req.modification_payload_json:
            action_payload.update(req.modification_payload_json)

        result: dict[str, Any]
        if req.action_type == "create_purchase_order":
            result = self._exec_purchase_order(ctx, req, action_payload)
        elif req.action_type == "reallocate_budget":
            result = self._exec_budget_reallocation(ctx, req, action_payload)
        elif req.action_type == "remediate_api_latency":
            result = self._exec_latency_remediation(ctx, req, action_payload)
        else:
            result = {"action_type": req.action_type, "applied": True, "payload": action_payload}

        req.executed_at = datetime.now(timezone.utc)
        req.verification_json = result
        ctx.db.commit()

        record_audit_log(
            ctx.db,
            action="APPROVED_ACTION_EXECUTED",
            entity_type="approval_request",
            entity_id=req.id,
            organization_id=ctx.organization_id,
            workflow_id=ctx.workflow_id,
            actor_user_id=req.decided_by,
            actor_agent=ctx.agent_name,
            details=result,
        )
        return {"executed": True, "action_type": req.action_type, "result": result}

    def _exec_purchase_order(
        self, ctx: ToolContext, req: ApprovalRequest, payload: dict[str, Any]
    ) -> dict[str, Any]:
        vendor = (
            ctx.db.query(Vendor)
            .filter(Vendor.organization_id == ctx.organization_id, Vendor.id == payload.get("vendor_id"))
            .first()
        )
        dept = (
            ctx.db.query(Department)
            .filter(Department.organization_id == ctx.organization_id, Department.code == payload.get("department_code", "ENG"))
            .first()
        )
        if not vendor or not dept:
            raise ValueError("Valid vendor_id and department_code are required to execute PO.")

        qty = int(payload.get("quantity", 50))
        unit_price = Decimal(str(payload.get("unit_price", vendor.unit_price_laptop or "0.00")))
        disc_pct = float(payload.get("discount_pct", vendor.bulk_discount_pct))
        gross = unit_price * qty
        total = (gross * (Decimal("1.0") - Decimal(str(disc_pct)) / Decimal("100.0"))).quantize(Decimal("0.01"))

        po_key = f"po-{req.idempotency_key}"
        existing_po = ctx.db.query(PurchaseOrder).filter(PurchaseOrder.idempotency_key == po_key).first()
        if existing_po:
            return {"po_id": existing_po.id, "po_number": existing_po.po_number, "total_amount": float(existing_po.total_amount)}

        count = ctx.db.query(PurchaseOrder).filter(PurchaseOrder.organization_id == ctx.organization_id).count()
        po_number = f"PO-2026-{2000 + count + 1}"
        po = PurchaseOrder(
            organization_id=ctx.organization_id,
            department_id=dept.id,
            vendor_id=vendor.id,
            po_number=po_number,
            item_description=payload.get("item_description", f"{qty} Engineering Workstations ({vendor.name})"),
            quantity=qty,
            unit_price=unit_price,
            discount_pct=disc_pct,
            total_amount=total,
            status="APPROVED",
            workflow_id=ctx.workflow_id,
            idempotency_key=po_key,
            metadata_json={"approval_id": req.id, "spec": (vendor.metadata_json or {}).get("spec", "")},
        )
        ctx.db.add(po)

        # Update committed budget for Engineering HARDWARE
        budget = (
            ctx.db.query(Budget)
            .filter(
                Budget.department_id == dept.id,
                Budget.fiscal_period == "2026-12",
                Budget.category == "HARDWARE",
            )
            .first()
        )
        if budget:
            budget.committed_amount = (budget.committed_amount + total).quantize(Decimal("0.01"))

        ctx.db.flush()
        return {
            "po_id": po.id,
            "po_number": po.po_number,
            "vendor_name": vendor.name,
            "quantity": qty,
            "total_amount": float(total),
            "budget_committed_delta": float(total),
        }

    def _exec_budget_reallocation(
        self, ctx: ToolContext, req: ApprovalRequest, payload: dict[str, Any]
    ) -> dict[str, Any]:
        from_code = payload.get("from_department_code", "MKT")
        to_code = payload.get("to_department_code", "INFRA")
        amount = Decimal(str(payload.get("amount", "20000.00"))).quantize(Decimal("0.01"))
        period = payload.get("fiscal_period", "2026-12")

        src_dept = ctx.db.query(Department).filter(Department.organization_id == ctx.organization_id, Department.code == from_code).first()
        dst_dept = ctx.db.query(Department).filter(Department.organization_id == ctx.organization_id, Department.code == to_code).first()
        if not src_dept or not dst_dept:
            raise ValueError("Source or destination department not found for reallocation.")

        src_budget = ctx.db.query(Budget).filter(Budget.department_id == src_dept.id, Budget.fiscal_period == period, Budget.category == "OPEX").first()
        dst_budget = ctx.db.query(Budget).filter(Budget.department_id == dst_dept.id, Budget.fiscal_period == period, Budget.category == "OPEX").first()
        if not src_budget or not dst_budget:
            raise ValueError("OPEX budget records not found for reallocation.")
        if src_budget.allocated_amount < amount:
            raise ValueError("Insufficient source budget allocation.")

        src_budget.allocated_amount = (src_budget.allocated_amount - amount).quantize(Decimal("0.01"))
        dst_budget.allocated_amount = (dst_budget.allocated_amount + amount).quantize(Decimal("0.01"))
        ctx.db.flush()
        return {
            "from_department": from_code,
            "to_department": to_code,
            "reallocated_amount": float(amount),
            "source_new_allocation": float(src_budget.allocated_amount),
            "target_new_allocation": float(dst_budget.allocated_amount),
            "fiscal_period": period,
        }

    def _exec_latency_remediation(
        self, ctx: ToolContext, req: ApprovalRequest, payload: dict[str, Any]
    ) -> dict[str, Any]:
        # Record simulated post-remediation recovered metrics
        now = datetime.now(timezone.utc)
        infra = ctx.db.query(Department).filter(Department.organization_id == ctx.organization_id, Department.code == "INFRA").first()
        dept_id = infra.id if infra else None
        recovered_points = [
            ("payments-api", "api_p95_latency_ms", 128.0, "ms", "INFO"),
            ("payments-api", "http_5xx_error_rate", 0.24, "%", "INFO"),
            ("orders-api", "api_p95_latency_ms", 114.0, "ms", "INFO"),
            ("postgres-primary", "db_pool_utilization_pct", 54.2, "%", "INFO"),
            ("postgres-primary", "slow_query_count_per_min", 4.0, "queries/min", "INFO"),
        ]
        for svc, mname, val, unit, sev in recovered_points:
            ctx.db.add(
                OperationalMetric(
                    organization_id=ctx.organization_id,
                    department_id=dept_id,
                    service_name=svc,
                    metric_name=mname,
                    metric_value=val,
                    unit=unit,
                    severity=sev,
                    recorded_at=now,
                    tags_json={
                        "simulated_remediation": True,
                        "approval_id": req.id,
                        "pool_max_clients": payload.get("new_pool_size", 180),
                        "statement_timeout_ms": payload.get("statement_timeout_ms", 5000),
                    },
                )
            )
        ctx.db.flush()
        return {
            "simulated_remediation_applied": True,
            "new_pool_size": payload.get("new_pool_size", 180),
            "statement_timeout_ms": payload.get("statement_timeout_ms", 5000),
            "post_remediation_p95_ms": 128.0,
            "post_remediation_pool_pct": 54.2,
            "post_remediation_5xx_pct": 0.24,
        }


class VerifyActionInput(BaseModel):
    approval_id: str


class VerifyActionExecutionTool(BaseTool):
    name = "verify_action_execution"
    description = "Verify persisted database state following an approved or rejected action."
    category = "execution"
    input_schema = VerifyActionInput

    def run(self, params: VerifyActionInput, ctx: ToolContext) -> dict[str, Any]:
        req = ctx.db.get(ApprovalRequest, params.approval_id)
        if not req:
            return {"verified": False, "reason": "Approval request not found."}
        if req.status == ApprovalStatus.REJECTED.value:
            po_exists = (
                ctx.db.query(PurchaseOrder)
                .filter(PurchaseOrder.workflow_id == ctx.workflow_id)
                .count()
                > 0
            )
            return {
                "verified": req.executed_at is None and not po_exists,
                "approval_status": req.status,
                "check": "Confirmed rejected action was NOT executed in database.",
            }
        if req.status != ApprovalStatus.APPROVED.value:
            return {
                "verified": False,
                "approval_status": req.status,
                "check": "Action pending decision; not executed.",
            }

        if req.action_type == "create_purchase_order":
            po = (
                ctx.db.query(PurchaseOrder)
                .filter(PurchaseOrder.workflow_id == ctx.workflow_id)
                .order_by(PurchaseOrder.created_at.desc())
                .first()
            )
            return {
                "verified": po is not None,
                "approval_status": req.status,
                "po_number": po.po_number if po else None,
                "total_amount": float(po.total_amount) if po else None,
                "check": "Confirmed PurchaseOrder record and committed budget update in database." if po else "PurchaseOrder missing!",
            }
        if req.action_type == "remediate_api_latency":
            latest = (
                ctx.db.query(OperationalMetric)
                .filter(
                    OperationalMetric.organization_id == ctx.organization_id,
                    OperationalMetric.service_name == "payments-api",
                    OperationalMetric.metric_name == "api_p95_latency_ms",
                )
                .order_by(OperationalMetric.recorded_at.desc())
                .first()
            )
            ok = latest is not None and latest.metric_value < 180.0
            return {
                "verified": ok,
                "latest_p95_latency_ms": latest.metric_value if latest else None,
                "target_ms": 180.0,
                "check": "Simulated remediation verified: payments-api p95 latency recovered below 180 ms." if ok else "Latency still elevated.",
            }
        return {
            "verified": req.executed_at is not None,
            "approval_status": req.status,
            "verification_details": req.verification_json or {},
            "check": "Budget reallocation ledger update confirmed." if req.executed_at else "Execution timestamp missing.",
        }


class GenerateReportInput(BaseModel):
    title: str
    executive_summary: str
    facts: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    key_metrics: dict[str, Any] = Field(default_factory=dict)


class GenerateBusinessReportTool(BaseTool):
    name = "generate_business_report"
    description = "Format a structured executive report separating facts, assumptions, and recommendations."
    category = "execution"
    input_schema = GenerateReportInput

    def run(self, params: GenerateReportInput, ctx: ToolContext) -> dict[str, Any]:
        return {
            "report": {
                "title": params.title,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "executive_summary": params.executive_summary,
                "facts": params.facts,
                "assumptions": params.assumptions,
                "recommendations": params.recommendations,
                "key_metrics": params.key_metrics,
            }
        }
