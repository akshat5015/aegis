"use client";

import React, { useEffect, useState } from "react";
import { Bot, Wrench } from "lucide-react";
import { RequireAuth } from "@/components/RequireAuth";
import { StatusBadge } from "@/components/StatusBadge";
import { apiFetch } from "@/lib/api";
import { formatMs } from "@/lib/utils";
import type { AgentInfo } from "@/types/aegis";

interface ToolMeta {
  name: string;
  description: string;
  category: string;
  is_mutating: boolean;
  requires_approval: boolean;
}

export default function AgentsPage() {
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [tools, setTools] = useState<ToolMeta[]>([]);

  useEffect(() => {
    apiFetch<{ agents: AgentInfo[]; tools: ToolMeta[] }>("/agents")
      .then((res) => {
        setAgents(res.agents);
        setTools(res.tools);
      })
      .catch(() => undefined);
  }, []);

  return (
    <RequireAuth>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Agent Observatory</h1>
          <p className="mt-1 text-sm text-slate-400">
            Inspect the 7 specialized agents, least-privilege tool allowlists, execution history, and reliability
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {agents.map((ag) => (
            <div key={ag.name} className="aegis-card p-5 space-y-4">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <div className="rounded-lg border border-blue-500/30 bg-blue-500/10 p-2.5 text-blue-400">
                    <Bot className="h-5 w-5" />
                  </div>
                  <div>
                    <h2 className="text-base font-semibold text-white">{ag.name}</h2>
                    <div className="text-xs font-medium text-blue-300">{ag.role}</div>
                  </div>
                </div>
                <StatusBadge status={ag.current_status} />
              </div>

              <p className="text-xs leading-relaxed text-slate-300">{ag.responsibilities}</p>

              <div className="grid grid-cols-3 gap-2 rounded-lg border border-navy-800 bg-navy-950 p-3 text-center">
                <div>
                  <div className="text-sm font-bold text-white">{ag.total_executions}</div>
                  <div className="text-[10px] text-slate-400">Executions</div>
                </div>
                <div>
                  <div className="text-sm font-bold text-emerald-400">{ag.success_rate_pct}%</div>
                  <div className="text-[10px] text-slate-400">Success Rate</div>
                </div>
                <div>
                  <div className="text-sm font-bold text-violet-300">{formatMs(ag.avg_duration_ms)}</div>
                  <div className="text-[10px] text-slate-400">Avg Duration</div>
                </div>
              </div>

              <div>
                <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  Authorized Tools ({ag.authorized_tools.length})
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {ag.authorized_tools.map((tl) => (
                    <span
                      key={tl}
                      className="rounded border border-navy-700 bg-navy-950 px-2 py-0.5 font-mono text-[10px] text-cyan-300"
                    >
                      {tl}
                    </span>
                  ))}
                </div>
              </div>

              {ag.recent_executions.length > 0 && (
                <div className="border-t border-navy-800 pt-3">
                  <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    Recent Decisions
                  </div>
                  <div className="space-y-1.5">
                    {ag.recent_executions.slice(0, 2).map((re) => (
                      <div key={re.id} className="rounded bg-navy-950/70 px-2.5 py-1.5 text-[11px] text-slate-300">
                        <span className="font-medium text-white">{re.decision_summary}</span>
                        <span className="ml-2 font-mono text-[10px] text-slate-500">
                          ({formatMs(re.duration_ms)})
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Central Tool Registry */}
        <div className="aegis-card p-5">
          <h2 className="mb-3 flex items-center gap-2 text-base font-semibold text-white">
            <Wrench className="h-4 w-4 text-cyan-400" />
            Controlled Tool Registry ({tools.length} Tools)
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-navy-800 text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-4">Tool Name</th>
                  <th className="py-2 pr-4">Category</th>
                  <th className="py-2 pr-4">Description</th>
                  <th className="py-2">Guards</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-800/70">
                {tools.map((t) => (
                  <tr key={t.name}>
                    <td className="py-2.5 pr-4 font-mono text-cyan-300">{t.name}</td>
                    <td className="py-2.5 pr-4 uppercase text-slate-400">{t.category}</td>
                    <td className="py-2.5 pr-4 text-slate-300">{t.description}</td>
                    <td className="py-2.5">
                      <div className="flex gap-1">
                        {t.is_mutating && (
                          <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-300">
                            Mutating
                          </span>
                        )}
                        {t.requires_approval && (
                          <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[10px] text-rose-300">
                            HITL Gate
                          </span>
                        )}
                        {!t.is_mutating && (
                          <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] text-emerald-300">
                            Read-Only
                          </span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </RequireAuth>
  );
}
