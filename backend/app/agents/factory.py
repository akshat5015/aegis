"""Specialized agent registry factory."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.compliance import ComplianceAgent
from app.agents.financial import FinancialAnalystAgent
from app.agents.operations import OperationsAgent
from app.agents.planning import PlanningAgent
from app.agents.qa import QualityAssuranceAgent
from app.agents.reporting import ReportingAgent
from app.agents.research import ResearchAgent


def build_agent_registry() -> dict[str, BaseAgent]:
    agents: list[BaseAgent] = [
        PlanningAgent(),
        ResearchAgent(),
        FinancialAnalystAgent(),
        OperationsAgent(),
        ComplianceAgent(),
        QualityAssuranceAgent(),
        ReportingAgent(),
    ]
    return {agent.name: agent for agent in agents}


_agents: dict[str, BaseAgent] | None = None


def get_agent_registry() -> dict[str, BaseAgent]:
    global _agents
    if _agents is None:
        _agents = build_agent_registry()
    return _agents
