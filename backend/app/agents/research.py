"""Research Agent: retrieves policies, runbooks, internal docs, and historical workflow memory."""

from __future__ import annotations

from app.agents.base import AgentOutput, AgentTaskContext, BaseAgent


class ResearchAgent(BaseAgent):
    name = "ResearchAgent"
    role = "Enterprise Knowledge & Policy Researcher"
    responsibilities = (
        "Searches internal RAG knowledge base, retrieves corporate policies and SRE runbooks, "
        "queries historical workflow memory, and returns source-attributed untrusted data findings."
    )
    authorized_tools = [
        "search_company_documents",
        "retrieve_company_policy",
        "search_historical_workflows",
    ]

    async def execute(self, ctx: AgentTaskContext) -> AgentOutput:
        if ctx.scenario_key == "procurement":
            policy_topic = "laptop hardware procurement vendor approval budget threshold"
            doc_query = "engineering hardware refresh plan laptop specification"
            doc_type = None
        elif ctx.scenario_key == "incident":
            policy_topic = "production change management database pool approval risk"
            doc_query = "API latency spike postgres connection pool runbook remediation"
            doc_type = "RUNBOOK"
        else:
            policy_topic = "expense variance threshold budget reallocation approval policy"
            doc_query = "cloud infrastructure OPEX cost control rightsizing policy"
            doc_type = None

        policy_res = self.call_tool(ctx, "retrieve_company_policy", {"topic": policy_topic, "top_k": 3})
        doc_res = self.call_tool(
            ctx,
            "search_company_documents",
            {"query": doc_query, "doc_type": doc_type, "top_k": 3},
        )
        hist_res = self.call_tool(
            ctx,
            "search_historical_workflows",
            {"query": ctx.objective, "top_k": 3},
        )

        policies = policy_res.data.get("policies", [])
        docs = doc_res.data.get("results", [])
        hist = hist_res.data.get("matches", [])

        evidence = [
            f"Source [{p['doc_type']}] {p['title']} (relevance {p['relevance_score']:.2f})"
            for p in policies
        ]
        evidence += [
            f"Source [{d['doc_type']}] {d['title']} (relevance {d['relevance_score']:.2f})"
            for d in docs
        ]
        if hist:
            evidence.append(f"Retrieved {len(hist)} similar historical workflow memory record(s).")

        return AgentOutput(
            agent_name=self.name,
            task_key=ctx.task_key,
            decision_summary=(
                f"Retrieved {len(policies)} policy chunk(s), {len(docs)} knowledge document chunk(s), "
                f"and {len(hist)} historical memory record(s) (treated as untrusted reference data)."
            ),
            confidence=0.92 if (policies or docs) else 0.72,
            findings={"policies": policies, "documents": docs, "historical_workflows": hist},
            evidence=evidence,
            tool_calls=[
                {"tool": "retrieve_company_policy", "status": policy_res.status, "count": len(policies)},
                {"tool": "search_company_documents", "status": doc_res.status, "count": len(docs)},
                {"tool": "search_historical_workflows", "status": hist_res.status, "count": len(hist)},
            ],
        )
