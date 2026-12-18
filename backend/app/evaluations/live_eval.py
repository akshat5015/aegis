"""Live local-model evaluation suite (runs against Ollama/Transformers when available).

Usage:
    python -m app.evaluations.live_eval
"""

from __future__ import annotations

import asyncio
import json
import sys

from app.agents.planning import PlanningAgent
from app.core.config import get_settings
from app.providers.factory import build_llm_provider
from app.tools.registry import get_tool_registry

LIVE_PROMPTS = [
    "Investigate why operational expenses increased this month and recommend corrective actions.",
    "Evaluate vendors for 50 engineering laptops, check budget, and prepare a purchase order.",
    "Investigate the sudden increase in API latency and identify the likely root cause.",
]


async def main() -> int:
    settings = get_settings()
    llm = build_llm_provider(settings, force_mode="local")
    health = await llm.health_check()
    print(json.dumps({"health_check": health}, indent=2))
    if health.get("status") not in ("ok", "ready"):
        print("Live local model is unavailable. Start Ollama and pull the configured model first.")
        return 1

    planner = PlanningAgent()
    registry = get_tool_registry()
    results = []
    for prompt in LIVE_PROMPTS:
        plan, meta = await planner.build_plan(
            objective=prompt,
            scenario_hint=None,
            available_tools=registry.list_names(),
            llm=llm,
        )
        results.append(
            {
                "objective": prompt,
                "task_count": len(plan.tasks),
                "fallback_used": meta.get("fallback_used", False),
                "inference_ms": meta.get("inference_ms"),
                "tokens_in": meta.get("tokens_in"),
                "tokens_out": meta.get("tokens_out"),
            }
        )
    print(json.dumps({"live_evaluation": results}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
