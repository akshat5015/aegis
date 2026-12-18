"""Financial tools performing exact Python calculations on PostgreSQL/SQLAlchemy records."""

from __future__ import annotations

import statistics
from collections import defaultdict
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.models.entities import Budget, Department, FinancialRecord
from app.tools.base import BaseTool, ToolContext


class ExpenseRecordsInput(BaseModel):
    period: str | None = Field(default=None, description="Optional YYYY-MM period filter")
    department_code: str | None = Field(default=None, description="Optional department code (e.g., ENG, INFRA)")
    cost_type: str | None = Field(default=None, description="OPEX or CAPEX")
    limit: int = Field(default=200, ge=1, le=500)


class GetExpenseRecordsTool(BaseTool):
    name = "get_expense_records"
    description = "Retrieve financial expense records filtered by period, department, and cost type."
    category = "financial"
    input_schema = ExpenseRecordsInput

    def run(self, params: ExpenseRecordsInput, ctx: ToolContext) -> dict[str, Any]:
        q = (
            ctx.db.query(FinancialRecord, Department)
            .join(Department, Department.id == FinancialRecord.department_id)
            .filter(FinancialRecord.organization_id == ctx.organization_id)
        )
        if params.period:
            q = q.filter(FinancialRecord.period == params.period)
        if params.department_code:
            q = q.filter(Department.code == params.department_code.upper())
        if params.cost_type:
            q = q.filter(FinancialRecord.cost_type == params.cost_type.upper())
        rows = q.order_by(FinancialRecord.period.desc(), FinancialRecord.amount.desc()).limit(params.limit).all()

        records = [
            {
                "id": rec.id,
                "period": rec.period,
                "department_code": dept.code,
                "department_name": dept.name,
                "category": rec.category,
                "vendor_name": rec.vendor_name,
                "description": rec.description,
                "amount": float(rec.amount),
                "cost_type": rec.cost_type,
                "record_date": rec.record_date.isoformat(),
            }
            for rec, dept in rows
        ]
        total = round(sum(r["amount"] for r in records), 2)
        return {"count": len(records), "total_amount": total, "records": records}


class DepartmentBudgetInput(BaseModel):
    department_code: str | None = Field(default=None)
    fiscal_period: str = Field(default="2026-12")
    category: str | None = Field(default=None)


class GetDepartmentBudgetTool(BaseTool):
    name = "get_department_budget"
    description = "Retrieve allocated, committed, spent, and remaining budget figures per department."
    category = "financial"
    input_schema = DepartmentBudgetInput

    def run(self, params: DepartmentBudgetInput, ctx: ToolContext) -> dict[str, Any]:
        q = (
            ctx.db.query(Budget, Department)
            .join(Department, Department.id == Budget.department_id)
            .filter(Department.organization_id == ctx.organization_id, Budget.fiscal_period == params.fiscal_period)
        )
        if params.department_code:
            q = q.filter(Department.code == params.department_code.upper())
        if params.category:
            q = q.filter(Budget.category == params.category.upper())

        rows = q.all()
        items = []
        for b, d in rows:
            allocated = float(b.allocated_amount)
            committed = float(b.committed_amount)
            spent = float(b.spent_amount)
            remaining = round(allocated - committed - spent, 2)
            utilization = round(((committed + spent) / allocated) * 100.0, 2) if allocated > 0 else 0.0
            items.append(
                {
                    "budget_id": b.id,
                    "department_code": d.code,
                    "department_name": d.name,
                    "fiscal_period": b.fiscal_period,
                    "category": b.category,
                    "allocated_amount": allocated,
                    "committed_amount": committed,
                    "spent_amount": spent,
                    "remaining_amount": remaining,
                    "utilization_pct": utilization,
                }
            )
        return {"fiscal_period": params.fiscal_period, "budgets": items}


class MonthlyExpensesInput(BaseModel):
    cost_type: str = Field(default="OPEX")


class CalculateMonthlyExpensesTool(BaseTool):
    name = "calculate_monthly_expenses"
    description = "Compute exact monthly expense totals and department breakdowns using Python Decimal arithmetic."
    category = "financial"
    input_schema = MonthlyExpensesInput

    def run(self, params: MonthlyExpensesInput, ctx: ToolContext) -> dict[str, Any]:
        rows = (
            ctx.db.query(FinancialRecord, Department)
            .join(Department, Department.id == FinancialRecord.department_id)
            .filter(
                FinancialRecord.organization_id == ctx.organization_id,
                FinancialRecord.cost_type == params.cost_type.upper(),
            )
            .all()
        )
        monthly_totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
        dept_monthly: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: Decimal("0.00")))
        for rec, dept in rows:
            monthly_totals[rec.period] += rec.amount
            dept_monthly[rec.period][dept.code] += rec.amount

        ordered_periods = sorted(monthly_totals.keys())
        series = [
            {
                "period": p,
                "total": float(monthly_totals[p].quantize(Decimal("0.01"))),
                "by_department": {
                    k: float(v.quantize(Decimal("0.01"))) for k, v in sorted(dept_monthly[p].items())
                },
            }
            for p in ordered_periods
        ]
        return {"cost_type": params.cost_type.upper(), "periods": ordered_periods, "monthly_series": series}


class ComparePeriodsInput(BaseModel):
    current_period: str = Field(default="2026-12")
    baseline_period: str | None = Field(default=None, description="If omitted, uses average of all prior periods")
    cost_type: str = Field(default="OPEX")


class CompareExpensePeriodsTool(BaseTool):
    name = "compare_expense_periods"
    description = "Compare current period spending against a prior month or historical baseline average."
    category = "financial"
    input_schema = ComparePeriodsInput

    def run(self, params: ComparePeriodsInput, ctx: ToolContext) -> dict[str, Any]:
        calc = CalculateMonthlyExpensesTool().run(MonthlyExpensesInput(cost_type=params.cost_type), ctx)
        series = calc["monthly_series"]
        if not series:
            return {"error": "No expense records available for comparison."}

        current_row = next((r for r in series if r["period"] == params.current_period), series[-1])
        current_period = current_row["period"]
        if params.baseline_period:
            base_rows = [r for r in series if r["period"] == params.baseline_period]
            baseline_label = params.baseline_period
        else:
            base_rows = [r for r in series if r["period"] < current_period]
            baseline_label = f"avg({base_rows[0]['period']}..{base_rows[-1]['period']})" if base_rows else current_period

        if not base_rows:
            base_rows = [current_row]

        baseline_total = round(sum(r["total"] for r in base_rows) / len(base_rows), 2)
        current_total = round(current_row["total"], 2)
        delta_abs = round(current_total - baseline_total, 2)
        delta_pct = round((delta_abs / baseline_total) * 100.0, 2) if baseline_total > 0 else 0.0

        all_depts = set(current_row["by_department"].keys())
        for r in base_rows:
            all_depts.update(r["by_department"].keys())

        dept_deltas = []
        for code in sorted(all_depts):
            cur = round(current_row["by_department"].get(code, 0.0), 2)
            base = round(sum(r["by_department"].get(code, 0.0) for r in base_rows) / len(base_rows), 2)
            d_abs = round(cur - base, 2)
            d_pct = round((d_abs / base) * 100.0, 2) if base > 0 else 0.0
            share = round((d_abs / delta_abs) * 100.0, 2) if delta_abs > 0 and d_abs > 0 else 0.0
            dept_deltas.append(
                {
                    "department_code": code,
                    "current_amount": cur,
                    "baseline_amount": base,
                    "delta_amount": d_abs,
                    "delta_pct": d_pct,
                    "share_of_total_increase_pct": share,
                }
            )
        dept_deltas.sort(key=lambda x: x["delta_amount"], reverse=True)

        return {
            "current_period": current_period,
            "baseline_label": baseline_label,
            "current_total": current_total,
            "baseline_total": baseline_total,
            "delta_amount": delta_abs,
            "delta_pct": delta_pct,
            "department_comparison": dept_deltas,
        }


class AnomalyDetectionInput(BaseModel):
    current_period: str = Field(default="2026-12")
    variance_threshold_pct: float = Field(default=12.0, ge=1.0, le=200.0)
    cost_type: str = Field(default="OPEX")


class DetectSpendingAnomaliesTool(BaseTool):
    name = "detect_spending_anomalies"
    description = "Detect category and department spending anomalies using historical mean, std dev z-score, and % variance."
    category = "financial"
    input_schema = AnomalyDetectionInput

    def run(self, params: AnomalyDetectionInput, ctx: ToolContext) -> dict[str, Any]:
        rows = (
            ctx.db.query(FinancialRecord, Department)
            .join(Department, Department.id == FinancialRecord.department_id)
            .filter(
                FinancialRecord.organization_id == ctx.organization_id,
                FinancialRecord.cost_type == params.cost_type.upper(),
            )
            .all()
        )
        # Group by (dept_code, category, vendor_name) -> {period: amount}
        grouped: dict[tuple[str, str, str, str], dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for rec, dept in rows:
            grouped[(dept.code, dept.name, rec.category, rec.vendor_name)][rec.period] += float(rec.amount)

        anomalies = []
        for (dcode, dname, category, vendor), period_map in grouped.items():
            cur_val = round(period_map.get(params.current_period, 0.0), 2)
            hist_vals = [val for p, val in period_map.items() if p < params.current_period]
            if not hist_vals or cur_val == 0.0:
                continue
            mean_val = statistics.mean(hist_vals)
            std_val = statistics.pstdev(hist_vals) if len(hist_vals) > 1 else 0.0
            delta = cur_val - mean_val
            pct_var = (delta / mean_val) * 100.0 if mean_val > 0 else 0.0
            z_score = (delta / std_val) if std_val > 1e-6 else (10.0 if delta > 5000 else 0.0)
            if pct_var >= params.variance_threshold_pct and delta > 2000:
                anomalies.append(
                    {
                        "department_code": dcode,
                        "department_name": dname,
                        "category": category,
                        "vendor_name": vendor,
                        "current_amount": cur_val,
                        "historical_avg": round(mean_val, 2),
                        "delta_amount": round(delta, 2),
                        "variance_pct": round(pct_var, 2),
                        "z_score": round(z_score, 2),
                        "severity": "CRITICAL" if pct_var >= 25.0 or delta >= 25000 else "HIGH" if pct_var >= 18.0 else "MEDIUM",
                    }
                )
        anomalies.sort(key=lambda x: x["delta_amount"], reverse=True)
        total_excess = round(sum(a["delta_amount"] for a in anomalies), 2)
        return {
            "current_period": params.current_period,
            "threshold_pct": params.variance_threshold_pct,
            "anomaly_count": len(anomalies),
            "total_excess_amount": total_excess,
            "anomalies": anomalies,
        }
