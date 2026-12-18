"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { RequireAuth } from "@/components/RequireAuth";
import { StatusBadge } from "@/components/StatusBadge";
import { apiFetch } from "@/lib/api";
import { formatDate, formatMs } from "@/lib/utils";
import type { WorkflowSummary } from "@/types/aegis";

export default function HistoryPage() {
  const [workflows, setWorkflows] = useState<WorkflowSummary[]>([]);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    const q = filter ? `?status=${filter}` : "";
    apiFetch<{ workflows: WorkflowSummary[] }>(`/workflows${q}`)
      .then((res) => setWorkflows(res.workflows))
      .catch(() => undefined);
  }, [filter]);

  return (
    <RequireAuth>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">Workflow History</h1>
            <p className="mt-1 text-sm text-slate-400">
              Complete persistent execution logs, checkpoints, and verifiable outcomes
            </p>
          </div>
          <div className="flex gap-1.5 rounded-lg border border-navy-700 bg-navy-900 p-1 text-xs">
            {["", "COMPLETED", "WAITING_APPROVAL", "FAILED", "CANCELLED"].map((st) => (
              <button
                key={st || "ALL"}
                onClick={() => setFilter(st)}
                className={`rounded-md px-3 py-1.5 font-medium transition ${
                  filter === st ? "bg-blue-600/20 text-blue-300" : "text-slate-400 hover:text-white"
                }`}
              >
                {st ? st.replace("_", " ") : "All"}
              </button>
            ))}
          </div>
        </div>

        <div className="aegis-card overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-navy-800 bg-navy-950/60 text-[11px] uppercase tracking-wider text-slate-400">
                <th className="px-4 py-3">Workflow</th>
                <th className="px-4 py-3">Scenario</th>
                <th className="px-4 py-3">Provider / Model</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Duration</th>
                <th className="px-4 py-3">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-navy-800/70">
              {workflows.map((wf) => (
                <tr key={wf.id} className="hover:bg-navy-850/60">
                  <td className="px-4 py-3">
                    <Link
                      href={`/history/${wf.id}`}
                      className="font-semibold text-slate-100 hover:text-blue-400"
                    >
                      {wf.title}
                    </Link>
                    <div className="mt-0.5 line-clamp-1 text-[11px] text-slate-400">{wf.objective}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-slate-300">
                    {wf.scenario_key || "custom"}
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-cyan-300">
                    {wf.provider_used}/{wf.model_used}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={wf.status} />
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-300">{formatMs(wf.duration_ms)}</td>
                  <td className="px-4 py-3 text-slate-400">{formatDate(wf.created_at)}</td>
                </tr>
              ))}
              {workflows.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-slate-400">
                    No workflows found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </RequireAuth>
  );
}
