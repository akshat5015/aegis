"""Planning Agent: dynamically decomposes business objectives into a dependency-aware DAG."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.agents.base import AgentOutput, AgentTaskContext, BaseAgent
from app.providers.base import LLMMessage, LLMRequest
from app.providers.demo_provider import classify_objective

VALID_AGENTS = {
    "ResearchAgent",
    "FinancialAnalystAgent",
    "OperationsAgent",
    "ComplianceAgent",
    "QualityAssuranceAgent",
    "ReportingAgent",
}


class PlannedTask(BaseModel):
    task_key: str = Field(..., min_length=2, max_length=64)
    name: str
    description: str = ""
    agent_name: str
    depends_on: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    node_type: Literal["agent", "approval", "verification", "report"] = "agent"


class ExecutionPlan(BaseModel):
    scenario_key: str = "general_operations"
    title: str
    rationale: str = ""
    tasks: list[PlannedTask] = Field(..., min_length=2, max_length=12)


def assign_waves(tasks: list[PlannedTask]) -> dict[str, int]:
    """Topologically compute parallel execution wave index for each task."""
    known = {t.task_key for t in tasks}
    deps = {t.task_key: [d for d in t.depends_on if d in known and d != t.task_key] for t in tasks}
    waves: dict[str, int] = {}
    for _ in range(len(tasks) + 1):
        progressed = False
        for t in tasks:
            if t.task_key in waves:
                continue
            tdeps = deps[t.task_key]
            if all(d in waves for d in tdeps):
                waves[t.task_key] = 0 if not tdeps else max(waves[d] for d in tdeps) + 1
                progressed = True
        if not progressed:
            break
    # Fallback for any cycle: place sequentially after current max
    next_wave = (max(waves.values()) + 1) if waves else 0
    for t in tasks:
        if t.task_key not in waves:
            waves[t.task_key] = next_wave
            next_wave += 1
    return waves


class PlanningAgent(BaseAgent):
    name = "PlanningAgent"
    role = "Strategic Workflow Planner"
    responsibilities = (
        "Interprets natural-language enterprise objectives, selects specialized agents and "
        "authorized tools, detects dependencies for parallel execution, and produces a validated DAG plan."
    )
    authorized_tools = ["search_historical_workflows"]

    async def build_plan(
        self,
        *,
        objective: str,
        scenario_hint: str | None,
        available_tools: list[str],
        llm,
    ) -> tuple[ExecutionPlan, dict[str, Any]]:
        scenario_key = scenario_hint or classify_objective(objective)
        system_prompt = (
            "You are the AEGIS PlanningAgent. Decompose the business objective into a structured "
            "execution DAG using ONLY these agents: "
            f"{sorted(VALID_AGENTS)}. "
            f"Available tools: {available_tools}. "
            "Independent retrieval tasks MUST have empty depends_on lists so they run in parallel. "
            "Always include ComplianceAgent before sensitive actions, QualityAssuranceAgent validation, "
            "an approval node (node_type='approval'), execution/verification, and a final ReportingAgent."
        )
        req = LLMRequest(
            messages=[
                LLMMessage(role="system", content=system_prompt),
                LLMMessage(role="user", content=f"Objective: {objective}"),
            ],
            temperature=0.1,
            max_tokens=1800,
            task_hint="plan",
            context={"objective": objective, "scenario_key": scenario_key},
        )
        try:
            plan, resp = await llm.generate_structured(req, ExecutionPlan)
            # Sanitize agent names & tool names strictly against allowlists
            valid_tool_set = set(available_tools)
            known_keys = {t.task_key for t in plan.tasks}
            for task in plan.tasks:
                if task.agent_name not in VALID_AGENTS:
                    task.agent_name = "OperationsAgent"
                task.allowed_tools = [tl for tl in task.allowed_tools if tl in valid_tool_set]
                task.depends_on = [d for d in task.depends_on if d in known_keys and d != task.task_key]
            meta = {
                "provider": resp.provider,
                "model": resp.model,
                "tokens_in": resp.tokens_in,
                "tokens_out": resp.tokens_out,
                "inference_ms": resp.inference_ms,
                "is_demo": resp.is_demo,
            }
            return plan, meta
        except Exception as exc:
            # If live local LLM emits malformed JSON on first try, fall back cleanly to safe template
            from app.providers.demo_provider import DemoProvider

            fallback = DemoProvider()
            plan, resp = await fallback.generate_structured(req, ExecutionPlan)
            meta = {
                "provider": llm.provider_name,
                "model": llm.model_name,
                "tokens_in": resp.tokens_in,
                "tokens_out": resp.tokens_out,
                "inference_ms": resp.inference_ms,
                "fallback_used": True,
                "fallback_reason": f"Structured plan validation fallback: {exc}",
            }
            return plan, meta

    async def execute(self, ctx: AgentTaskContext) -> AgentOutput:
        plan, meta = await self.build_plan(
            objective=ctx.objective,
            scenario_hint=ctx.scenario_key,
            available_tools=ctx.registry.list_names(),
            llm=ctx.llm,
        )
        return AgentOutput(
            agent_name=self.name,
            task_key=ctx.task_key,
            decision_summary=f"Generated {len(plan.tasks)}-step execution DAG ({plan.scenario_key}).",
            confidence=0.94,
            findings={"plan": plan.model_dump(), "waves": assign_waves(plan.tasks)},
            evidence=[plan.rationale],
            tokens_in=meta.get("tokens_in", 0),
            tokens_out=meta.get("tokens_out", 0),
            inference_ms=meta.get("inference_ms", 0.0),
        )
