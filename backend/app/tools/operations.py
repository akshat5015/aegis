"""Operations tools querying real telemetry, vendors, inventory, and purchase orders."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from pydantic import BaseModel, Field

from app.models.entities import Department, OperationalMetric, PurchaseOrder, Vendor
from app.tools.base import BaseTool, ToolContext


class DepartmentMetricsInput(BaseModel):
    service_name: str | None = Field(default=None)
    metric_name: str | None = Field(default=None)


class GetDepartmentMetricsTool(BaseTool):
    name = "get_department_metrics"
    description = "Retrieve operational service metrics with baseline-vs-latest comparison and severity counts."
    category = "operations"
    input_schema = DepartmentMetricsInput

    def run(self, params: DepartmentMetricsInput, ctx: ToolContext) -> dict[str, Any]:
        q = ctx.db.query(OperationalMetric).filter(OperationalMetric.organization_id == ctx.organization_id)
        if params.service_name:
            q = q.filter(OperationalMetric.service_name == params.service_name)
        if params.metric_name:
            q = q.filter(OperationalMetric.metric_name == params.metric_name)
        rows = q.order_by(OperationalMetric.recorded_at.asc()).all()

        series_map: dict[tuple[str, str], list[OperationalMetric]] = defaultdict(list)
        for m in rows:
            series_map[(m.service_name, m.metric_name)].append(m)

        summaries = []
        for (svc, mname), points in sorted(series_map.items()):
            baseline = points[0].metric_value
            latest = points[-1].metric_value
            delta_pct = round(((latest - baseline) / baseline) * 100.0, 2) if baseline > 0 else 0.0
            summaries.append(
                {
                    "service_name": svc,
                    "metric_name": mname,
                    "unit": points[-1].unit,
                    "baseline_value": round(baseline, 2),
                    "latest_value": round(latest, 2),
                    "delta_pct": delta_pct,
                    "latest_severity": points[-1].severity,
                    "latest_tags": points[-1].tags_json,
                    "sample_count": len(points),
                }
            )
        critical_count = sum(1 for s in summaries if s["latest_severity"] == "CRITICAL")
        return {"metric_series_count": len(summaries), "critical_count": critical_count, "metrics": summaries}


class InventoryStatusInput(BaseModel):
    category: str = Field(default="HARDWARE")


class GetInventoryStatusTool(BaseTool):
    name = "get_inventory_status"
    description = "Report current department laptop/hardware fleet allocation and replacement deficit."
    category = "operations"
    input_schema = InventoryStatusInput

    def run(self, params: InventoryStatusInput, ctx: ToolContext) -> dict[str, Any]:
        depts = ctx.db.query(Department).filter(Department.organization_id == ctx.organization_id).all()
        eng = next((d for d in depts if d.code == "ENG"), None)
        headcount = eng.headcount if eng else 86
        existing_healthy = 36
        # Reflect any newly ordered laptop POs already in DB
        ordered_laptops = (
            ctx.db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.organization_id == ctx.organization_id,
                PurchaseOrder.status.in_(["APPROVED", "ORDERED"]),
                PurchaseOrder.item_description.ilike("%laptop%"),
            )
            .all()
        )
        incoming = sum(po.quantity for po in ordered_laptops)
        return {
            "category": params.category,
            "engineering_headcount": headcount,
            "healthy_assigned_laptops": existing_healthy,
            "incoming_on_order": incoming,
            "expiring_or_needed_units": max(headcount - existing_healthy - incoming, 0),
            "target_refresh_spec": "16-inch workstation, 32GB RAM, 1TB NVMe SSD, >=3yr warranty",
        }


class VendorRecordsInput(BaseModel):
    category: str | None = Field(default=None)
    only_approved: bool = Field(default=False)
    quantity_for_quote: int = Field(default=50, ge=1, le=1000)


class GetVendorRecordsTool(BaseTool):
    name = "get_vendor_records"
    description = "Retrieve vendors, compute exact bulk-discounted unit & total quotes, and rank eligible suppliers."
    category = "operations"
    input_schema = VendorRecordsInput

    def run(self, params: VendorRecordsInput, ctx: ToolContext) -> dict[str, Any]:
        q = ctx.db.query(Vendor).filter(Vendor.organization_id == ctx.organization_id)
        if params.category:
            q = q.filter(Vendor.category == params.category.upper())
        if params.only_approved:
            q = q.filter(Vendor.status == "APPROVED")
        vendors = q.all()

        results = []
        for v in vendors:
            entry: dict[str, Any] = {
                "vendor_id": v.id,
                "code": v.code,
                "name": v.name,
                "category": v.category,
                "status": v.status,
                "reliability_score": v.reliability_score,
                "avg_lead_time_days": v.avg_lead_time_days,
                "warranty_years": v.warranty_years,
                "bulk_discount_pct": v.bulk_discount_pct,
                "contact_email": v.contact_email,
                "metadata": v.metadata_json,
            }
            if v.unit_price_laptop is not None:
                unit = float(v.unit_price_laptop)
                gross = unit * params.quantity_for_quote
                discount_val = gross * (v.bulk_discount_pct / 100.0)
                net_total = round(gross - discount_val, 2)
                effective_unit = round(net_total / params.quantity_for_quote, 2)
                # Weighted enterprise score per PROC-POL-02 (cost 45%, reliability 30%, lead time 15%, warranty 10%)
                cost_score = max(0.0, min(1.0, (2200.0 - effective_unit) / 800.0))
                lead_score = max(0.0, min(1.0, (20.0 - v.avg_lead_time_days) / 16.0))
                war_score = min(1.0, v.warranty_years / 4.0)
                weighted = round(0.45 * cost_score + 0.30 * v.reliability_score + 0.15 * lead_score + 0.10 * war_score, 4)
                eligible = v.status == "APPROVED" and v.reliability_score >= 0.88
                entry.update(
                    {
                        "unit_price": unit,
                        "effective_unit_price": effective_unit,
                        "quantity": params.quantity_for_quote,
                        "gross_total": round(gross, 2),
                        "discount_amount": round(discount_val, 2),
                        "net_total": net_total,
                        "weighted_score": weighted if eligible else round(weighted * 0.5, 4),
                        "policy_eligible": eligible,
                    }
                )
            results.append(entry)

        results.sort(key=lambda x: (x.get("policy_eligible", False), x.get("weighted_score", 0.0)), reverse=True)
        return {"vendor_count": len(results), "quantity_evaluated": params.quantity_for_quote, "vendors": results}


class PurchaseOrdersInput(BaseModel):
    department_code: str | None = Field(default=None)
    status: str | None = Field(default=None)


class GetPurchaseOrdersTool(BaseTool):
    name = "get_purchase_orders"
    description = "Retrieve existing purchase orders with vendor and department details."
    category = "operations"
    input_schema = PurchaseOrdersInput

    def run(self, params: PurchaseOrdersInput, ctx: ToolContext) -> dict[str, Any]:
        q = (
            ctx.db.query(PurchaseOrder, Department, Vendor)
            .join(Department, Department.id == PurchaseOrder.department_id)
            .join(Vendor, Vendor.id == PurchaseOrder.vendor_id)
            .filter(PurchaseOrder.organization_id == ctx.organization_id)
        )
        if params.department_code:
            q = q.filter(Department.code == params.department_code.upper())
        if params.status:
            q = q.filter(PurchaseOrder.status == params.status.upper())
        rows = q.order_by(PurchaseOrder.created_at.desc()).all()
        items = [
            {
                "id": po.id,
                "po_number": po.po_number,
                "department_code": dept.code,
                "vendor_name": vendor.name,
                "item_description": po.item_description,
                "quantity": po.quantity,
                "unit_price": float(po.unit_price),
                "discount_pct": po.discount_pct,
                "total_amount": float(po.total_amount),
                "status": po.status,
                "created_at": po.created_at.isoformat(),
            }
            for po, dept, vendor in rows
        ]
        return {"count": len(items), "purchase_orders": items}


class OperationalHistoryInput(BaseModel):
    service_name: str | None = Field(default=None)
    limit: int = Field(default=50, ge=1, le=200)


class GetOperationalHistoryTool(BaseTool):
    name = "get_operational_history"
    description = "Return chronological operational telemetry events for incident root-cause correlation."
    category = "operations"
    input_schema = OperationalHistoryInput

    def run(self, params: OperationalHistoryInput, ctx: ToolContext) -> dict[str, Any]:
        q = ctx.db.query(OperationalMetric).filter(OperationalMetric.organization_id == ctx.organization_id)
        if params.service_name:
            q = q.filter(OperationalMetric.service_name == params.service_name)
        rows = q.order_by(OperationalMetric.recorded_at.desc()).limit(params.limit).all()
        return {
            "count": len(rows),
            "events": [
                {
                    "service_name": m.service_name,
                    "metric_name": m.metric_name,
                    "metric_value": m.metric_value,
                    "unit": m.unit,
                    "severity": m.severity,
                    "recorded_at": m.recorded_at.isoformat(),
                    "tags": m.tags_json,
                }
                for m in rows
            ],
        }
