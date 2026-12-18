"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { RequireAuth } from "@/components/RequireAuth";
import { StatusBadge } from "@/components/StatusBadge";
import { WorkflowGraph } from "@/components/WorkflowGraph";
import { apiFetch } from "@/lib/api";
import { formatDate, formatMs } from "@/lib/utils";
import type { WorkflowDetail } from "@/types/aegis";

export default function WorkflowDetailPage() {
  const params = useParams<{ id: string }>();
  const [detail, setDetail] = useState<WorkflowDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    apiFetch<WorkflowDetail>(`/workflows/${params.id}`)
      .then(setDetail)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load workflow."));
  }, [params?.id]);

  return (
    <RequireAuth>
      <div className="space-y-6">
        <Link href="/history" className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-400 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Workflow History
        </Link>

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
            {error}
          </div>
        )}

        {detail && (
          <>
            <div className="aegis-card p-5 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h1 className="text-xl font-bold text-white">{detail.workflow.title}</h1>
                <StatusBadge status={detail.workflow.status} />
              </div>
              <p className="text-sm text-slate-300">{detail.workflow.objective}</p>
              <div className="flex flex-wrap gap-4 pt-1 font-mono text-xs text-slate-400">
                <span>Provider: {detail.workflow.provider_used}/{detail.workflow.model_used}</span>
                <span>Duration: {formatMs(detail.workflow.duration_ms)}</span>
                <span>Checkpoints: {detail.checkpoints.length}</span>
                <span>Tools: {detail.tool_executions.length}</span>
                <span>Created: {formatDate(detail.workflow.created_at)}</span>
              </div>
            </div>

            <div className="space-y-2">
              <h2 className="text-sm font-semibold text-white">Workflow DAG Execution Graph</h2>
              <WorkflowGraph nodes={detail.graph.nodes} edges={detail.graph.edges} />
            </div>

            {detail.workflow.final_result?.executive_summary && (
              <div className="aegis-card p-5 space-y-3">
                <h2 className="text-base font-semibold text-white">Executive Summary</h2>
                <p className="text-sm text-slate-200">{detail.workflow.final_result.executive_summary}</p>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  <div>
                    <div className="mb-1 text-xs font-semibold text-emerald-400">Facts</div>
                    <ul className="space-y-1 text-xs text-slate-300">
                      {(detail.workflow.final_result.facts || []).map((f, i) => <li key={i}>• {f}</li>)}
                    </ul>
                  </div>
                  <div>
                    <div className="mb-1 text-xs font-semibold text-amber-400">Assumptions</div>
                    <ul className="space-y-1 text-xs text-slate-300">
                      {(detail.workflow.final_result.assumptions || []).map((a, i) => <li key={i}>• {a}</li>)}
                    </ul>
                  </div>
                  <div>
                    <div className="mb-1 text-xs font-semibold text-blue-400">Recommendations</div>
                    <ul className="space-y-1 text-xs text-slate-300">
                      {(detail.workflow.final_result.recommendations || []).map((r, i) => <li key={i}>• {r}</li>)}
                    </ul>
                  </div>
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="aegis-card p-5">
                <h3 className="mb-3 text-sm font-semibold text-white">
                  Persistent Checkpoints ({detail.checkpoints.length})
                </h3>
                <div className="space-y-1.5 text-xs">
                  {detail.checkpoints.map((cp) => (
                    <div key={cp.id} className="flex items-center justify-between rounded bg-navy-950 px-3 py-2">
                      <span className="font-mono text-cyan-300">v{cp.version} · {cp.node_name}</span>
                      <StatusBadge status={cp.workflow_status || "RUNNING"} className="px-2 py-0 text-[9px]" />
                    </div>
                  ))}
                </div>
              </div>

              <div className="aegis-card p-5">
                <h3 className="mb-3 text-sm font-semibold text-white">
                  Tool Executions ({detail.tool_executions.length})
                </h3>
                <div className="max-h-64 space-y-1.5 overflow-y-auto text-xs">
                  {detail.tool_executions.map((te) => (
                    <div key={te.id} className="flex items-center justify-between rounded bg-navy-950 px-3 py-2">
                      <div>
                        <span className="font-mono text-cyan-300">{te.tool_name}</span>
                        <span className="ml-2 text-slate-500">({te.agent_name})</span>
                      </div>
                      <StatusBadge status={te.status} className="px-2 py-0 text-[9px]" />
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </RequireAuth>
  );
}
