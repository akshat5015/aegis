"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Play, XCircle } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { RequireAuth } from "@/components/RequireAuth";
import { apiFetch } from "@/lib/api";
import { formatDate, formatMs } from "@/lib/utils";
import type { DashboardMetrics, EvaluationRunItem } from "@/types/aegis";

export default function AnalyticsPage() {
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [runs, setRuns] = useState<EvaluationRunItem[]>([]);
  const [running, setRunning] = useState(false);

  const load = useCallback(async () => {
    const [m, r] = await Promise.all([
      apiFetch<DashboardMetrics>("/dashboard/overview"),
      apiFetch<{ runs: EvaluationRunItem[] }>("/evaluations/runs"),
    ]);
    setMetrics(m);
    setRuns(r.runs);
  }, []);

  useEffect(() => {
    load().catch(() => undefined);
  }, [load]);

  async function runEvals() {
    setRunning(true);
    try {
      await apiFetch("/evaluations/run", { method: "POST" });
      await load();
    } finally {
      setRunning(false);
    }
  }

  const latest = runs[0];

  return (
    <RequireAuth>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">Analytics &amp; Evaluation Suite</h1>
            <p className="mt-1 text-sm text-slate-400">
              Empirical metrics derived from actual execution traces and 32 deterministic evaluation scenarios
            </p>
          </div>
          <button onClick={runEvals} disabled={running} className="aegis-btn-primary">
            <Play className="h-4 w-4" />
            {running ? "Running 32 Scenarios..." : "Run Evaluation Suite"}
          </button>
        </div>

        {metrics && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div className="aegis-card p-4">
              <div className="text-xs text-slate-400">Workflow Success Rate</div>
              <div className="mt-2 text-2xl font-bold text-emerald-400">{metrics.workflow_success_rate_pct}%</div>
            </div>
            <div className="aegis-card p-4">
              <div className="text-xs text-slate-400">Tool Success Rate</div>
              <div className="mt-2 text-2xl font-bold text-blue-400">{metrics.tool_success_rate_pct}%</div>
            </div>
            <div className="aegis-card p-4">
              <div className="text-xs text-slate-400">Retry Rate / Workflow</div>
              <div className="mt-2 text-2xl font-bold text-amber-400">{metrics.retry_rate_per_workflow}</div>
            </div>
            <div className="aegis-card p-4">
              <div className="text-xs text-slate-400">Avg Inference Time</div>
              <div className="mt-2 text-2xl font-bold text-violet-400">
                {formatMs(metrics.inference_stats.avg_inference_ms)}
              </div>
            </div>
          </div>
        )}

        {metrics && metrics.tool_breakdown.length > 0 && (
          <div className="aegis-card p-5">
            <h2 className="mb-4 text-sm font-semibold text-white">Tool Invocation Breakdown</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={metrics.tool_breakdown.slice(0, 10)}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis
                    dataKey="tool_name"
                    tick={{ fill: "#94a3b8", fontSize: 10 }}
                    tickFormatter={(v: string) => v.replaceAll("_", " ").slice(0, 16)}
                  />
                  <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0b1120",
                      borderColor: "#22304a",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="total" fill="#7c3aed" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {latest ? (
          <div className="aegis-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-white">
                  Latest Evaluation Run: {latest.passed_scenarios}/{latest.total_scenarios} Passed
                </h2>
                <div className="mt-0.5 text-xs text-slate-400">
                  {formatDate(latest.created_at)} · Mode: {latest.mode} · Provider: {latest.provider}/{latest.model} · Avg latency: {formatMs(latest.avg_execution_ms)}
                </div>
              </div>
              <div className="flex gap-3 text-xs font-mono">
                <span className="text-emerald-400">Task: {latest.task_completion_rate}%</span>
                <span className="text-blue-400">Tool: {latest.tool_success_rate}%</span>
                <span className="text-violet-400">Recovery: {latest.retry_recovery_rate}%</span>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
              {latest.results.map((r) => (
                <div
                  key={r.id}
                  className="flex items-start justify-between gap-2 rounded-lg border border-navy-800 bg-navy-950 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 font-medium text-slate-100">
                      {r.passed ? (
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                      ) : (
                        <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />
                      )}
                      <span className="font-mono text-[10px] text-slate-400">{r.id}</span>
                      <span className="truncate">{r.title}</span>
                    </div>
                    <div className="mt-0.5 truncate pl-5 text-[11px] text-slate-400">{r.detail}</div>
                  </div>
                  <span className="shrink-0 font-mono text-[10px] text-slate-500">{formatMs(r.duration_ms)}</span>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="aegis-card p-8 text-center text-sm text-slate-400">
            No evaluation runs recorded yet. Click <strong>Run Evaluation Suite</strong> to execute all 32 deterministic scenarios.
          </div>
        )}
      </div>
    </RequireAuth>
  );
}
