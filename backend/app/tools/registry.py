"""Tool registry factory registering all 18 enterprise tools."""

from __future__ import annotations

from app.tools.base import ToolRegistry
from app.tools.execution import (
    CreateActionProposalTool,
    ExecuteApprovedActionTool,
    GenerateBusinessReportTool,
    RequestHumanApprovalTool,
    VerifyActionExecutionTool,
)
from app.tools.financial import (
    CalculateMonthlyExpensesTool,
    CompareExpensePeriodsTool,
    DetectSpendingAnomaliesTool,
    GetDepartmentBudgetTool,
    GetExpenseRecordsTool,
)
from app.tools.knowledge import (
    RetrieveCompanyPolicyTool,
    SearchCompanyDocumentsTool,
    SearchHistoricalWorkflowsTool,
)
from app.tools.operations import (
    GetDepartmentMetricsTool,
    GetInventoryStatusTool,
    GetOperationalHistoryTool,
    GetPurchaseOrdersTool,
    GetVendorRecordsTool,
)


def build_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    # Financial (5)
    registry.register(GetExpenseRecordsTool())
    registry.register(GetDepartmentBudgetTool())
    registry.register(CalculateMonthlyExpensesTool())
    registry.register(CompareExpensePeriodsTool())
    registry.register(DetectSpendingAnomaliesTool())
    # Operations (5)
    registry.register(GetDepartmentMetricsTool())
    registry.register(GetInventoryStatusTool())
    registry.register(GetVendorRecordsTool())
    registry.register(GetPurchaseOrdersTool())
    registry.register(GetOperationalHistoryTool())
    # Knowledge (3)
    registry.register(SearchCompanyDocumentsTool())
    registry.register(RetrieveCompanyPolicyTool())
    registry.register(SearchHistoricalWorkflowsTool())
    # Execution (5)
    registry.register(CreateActionProposalTool())
    registry.register(RequestHumanApprovalTool())
    registry.register(ExecuteApprovedActionTool())
    registry.register(VerifyActionExecutionTool())
    registry.register(GenerateBusinessReportTool())
    return registry


_default_registry: ToolRegistry | None = None


def get_tool_registry() -> ToolRegistry:
    global _default_registry
    if _default_registry is None:
        _default_registry = build_tool_registry()
    return _default_registry
