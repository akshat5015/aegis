"""Knowledge & RAG tools retrieving enterprise policies, docs, and historical workflow memory."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.memory.long_term import search_workflow_memory
from app.memory.rag import retrieve_relevant_chunks
from app.tools.base import BaseTool, ToolContext


class SearchDocsInput(BaseModel):
    query: str = Field(..., min_length=2)
    doc_type: str | None = Field(default=None)
    top_k: int = Field(default=4, ge=1, le=10)


class SearchCompanyDocumentsTool(BaseTool):
    name = "search_company_documents"
    description = "Semantic RAG search across uploaded internal documents (returns untrusted attributed chunks)."
    category = "knowledge"
    input_schema = SearchDocsInput

    def run(self, params: SearchDocsInput, ctx: ToolContext) -> dict[str, Any]:
        chunks = retrieve_relevant_chunks(
            ctx.db,
            organization_id=ctx.organization_id,
            query=params.query,
            doc_type=params.doc_type,
            top_k=params.top_k,
        )
        return {"query": params.query, "result_count": len(chunks), "results": chunks}


class PolicyInput(BaseModel):
    topic: str = Field(..., min_length=2)
    top_k: int = Field(default=3, ge=1, le=8)


class RetrieveCompanyPolicyTool(BaseTool):
    name = "retrieve_company_policy"
    description = "Retrieve relevant corporate governance, expense, procurement, or change-control policies."
    category = "knowledge"
    input_schema = PolicyInput

    def run(self, params: PolicyInput, ctx: ToolContext) -> dict[str, Any]:
        chunks = retrieve_relevant_chunks(
            ctx.db,
            organization_id=ctx.organization_id,
            query=params.topic,
            doc_type="POLICY",
            top_k=params.top_k,
        )
        if not chunks:
            # Fallback to SOP/RUNBOOK when searching operational controls
            chunks = retrieve_relevant_chunks(
                ctx.db,
                organization_id=ctx.organization_id,
                query=params.topic,
                top_k=params.top_k,
            )
        return {"topic": params.topic, "policy_count": len(chunks), "policies": chunks}


class HistoricalWorkflowsInput(BaseModel):
    query: str = Field(..., min_length=2)
    top_k: int = Field(default=3, ge=1, le=10)


class SearchHistoricalWorkflowsTool(BaseTool):
    name = "search_historical_workflows"
    description = "Search long-term workflow memory for similar prior investigations, decisions, and outcomes."
    category = "knowledge"
    input_schema = HistoricalWorkflowsInput

    def run(self, params: HistoricalWorkflowsInput, ctx: ToolContext) -> dict[str, Any]:
        matches = search_workflow_memory(
            ctx.db,
            organization_id=ctx.organization_id,
            query=params.query,
            top_k=params.top_k,
        )
        return {"query": params.query, "match_count": len(matches), "matches": matches}
