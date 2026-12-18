"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Clock,
  Cpu,
  ShieldAlert,
  Workflow,
  XCircle,
} from "lucide-react";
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
import { StatusBadge } from "@/components/StatusBadge";
import { apiFetch } from "@/lib/api";
import { formatDate, formatMs } from "@/lib/utils";
import type { DashboardMetrics, WorkflowSummary } from "@/types/aegis";

function KpiCard({
  label,
  value,
  sub,
  icon: Icon,
  tone = "blue",
}: {
  label: string;
  value: string | number;
  sub?: string;
  icon: React.ElementType;
  tone?: "blue" | "emerald" | "amber" | "rose" | "violet";
}) {
  const toneCls = {
    blue: "text-blue-400 bg-blue-500/10 border-blue-500/20",
    emerald: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
    amber: "text-amber-400 bg-amber-500/10 border-amber-500/20",
    rose: "text-rose-400 bg-rose-500/10 border-rose-500/20",
    violet: "text-violet-400 bg-violet-500/10 border-violet-500/20",
  }[tone];

  return (
    <div className="aegis-card p-5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-slate-400">{label}</span>
        <div className={`rounded-lg border p-2 ${toneCls}`}>
          <Icon className="h-4 w-4" />
        </div>
      </div>
      <div className="mt-3 text-2xl font-bold tracking-tight text-white">{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-400">{sub}</div>}
    </div>
  );
}

export default function OverviewPage() {
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [recent, setRecent] = useState<WorkflowSummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<DashboardMetrics>("/dashboard/overview"),
      apiFetch<{ workflows: WorkflowSummary[] }>("/workflows?limit=6"),
    ])
      .then(([m, w]) => {
        setMetrics(m);
        setRecent(w.workflows);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load overview."));
  }, []);

  return (
    <RequireAuth>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">Enterprise Overview</h1>
            <p className="mt-1 text-sm text-slate-400">
              Real-time operational telemetry across autonomous workflows, specialized agents, and local inference
            </p>
          </div>
          <Link href="/command" className="aegis-btn-primary">
            Launch Autonomous Workflow
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
            {error}
          </div>
        )}

        {metrics && (
          <>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <KpiCard
                label="Total Workflows"
                value={metrics.total_workflows}
                sub={`${metrics.active_workflows} active · ${metrics.waiting_approval_workflows} paused`}
                icon={Workflow}
                tone="blue"
              />
              <KpiCard
                label="Completed"
                value={metrics.completed_workflows}
                sub={`${metrics.workflow_success_rate_pct}% success rate`}
                icon={CheckCircle2}
                tone="emerald"
              />
              <KpiCard
                label="Pending Approvals"
                value={metrics.pending_approvals}
                sub="Human-in-the-loop gates"
                icon={ShieldAlert}
                tone="amber"
              />
              <KpiCard
                label="Failed Workflows"
                value={metrics.failed_workflows}
                sub={`Avg retry rate: ${metrics.retry_rate_per_workflow}`}
                icon={XCircle}
                tone="rose"
              />
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <KpiCard
                label="Avg Execution Time"
                value={formatMs(metrics.avg_execution_ms)}
                sub="Completed workflow latency"
                icon={Clock}
                tone="violet"
              />
              <KpiCard
                label="Tool Call Reliability"
                value={`${metrics.tool_success_rate_pct}%`}
                sub={`${metrics.tool_total_calls} controlled invocations`}
                icon={Activity}
                tone="blue"
              />
              <KpiCard
                label="Local Inference Usage"
                value={`${metrics.inference_stats.total_model_calls} calls`}
                sub={`${metrics.inference_stats.total_tokens_in + metrics.inference_stats.total_tokens_out} tokens · avg ${formatMs(metrics.inference_stats.avg_inference_ms)}`}
                icon={Cpu}
                tone="emerald"
              />
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="aegis-card p-5">
                <div className="mb-4 flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-semibold text-white">Agent Utilization</h2>
                    <p className="text-xs text-slate-400">Executions per specialized agent</p>
                  </div>
                  <Link href="/agents" className="text-xs font-medium text-blue-400 hover:underline">
                    Observatory →
                  </Link>
                </div>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={metrics.agent_utilization}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis
                        dataKey="agent_name"
                        tick={{ fill: "#94a3b8", fontSize: 10 }}
                        tickFormatter={(v: string) => v.replace("Agent", "")}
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
                      <Bar dataKey="executions" fill="#3b82f6" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="aegis-card p-5">
                <div className="mb-4 flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-semibold text-white">Recent Workflows</h2>
                    <p className="text-xs text-slate-400">Latest persistent executions</p>
                  </div>
                  <Link href="/history" className="text-xs font-medium text-blue-400 hover:underline">
                    View all →
                  </Link>
                </div>
                <div className="space-y-2.5">
                  {recent.length === 0 ? (
                    <div className="rounded-lg border border-dashed border-navy-700 p-6 text-center text-xs text-slate-400">
                      No workflows yet. Launch a demonstration scenario from the Command Center.
                    </div>
                  ) : (
                    recent.map((wf) => (
                      <Link
                        key={wf.id}
                        href={`/history/${wf.id}`}
                        className="flex items-center justify-between gap-3 rounded-lg border border-navy-800 bg-navy-950/60 px-3.5 py-2.5 transition hover:border-navy-600"
                      >
                        <div className="min-w-0">
                          <div className="truncate text-xs font-semibold text-slate-100">{wf.title}</div>
                          <div className="mt-0.5 text-[11px] text-slate-400">
                            {formatDate(wf.created_at)} · {wf.mode.toUpperCase()} · {formatMs(wf.duration_ms)}
                          </div>
                        </div>
                        <StatusBadge status={wf.status} />
                      </Link>
                    ))
                  )}
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </RequireAuth>
  );
}
