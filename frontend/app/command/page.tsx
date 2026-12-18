"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Play,
  ShieldAlert,
  Square,
  Terminal,
  Wrench,
  XCircle,
} from "lucide-react";
import { RequireAuth } from "@/components/RequireAuth";
import { StatusBadge } from "@/components/StatusBadge";
import { WorkflowGraph } from "@/components/WorkflowGraph";
import { useAuth } from "@/components/AuthContext";
import { apiFetch, createWorkflowEventSource } from "@/lib/api";
import { formatMs } from "@/lib/utils";
import type { DemoScenario, WorkflowDetail, WorkflowEventItem } from "@/types/aegis";

export default function CommandCenterPage() {
  const { user } = useAuth();
  const [scenarios, setScenarios] = useState<DemoScenario[]>([]);
  const [objective, setObjective] = useState("");
  const [scenarioKey, setScenarioKey] = useState<string>("");
  const [launching, setLaunching] = useState(false);
  const [detail, setDetail] = useState<WorkflowDetail | null>(null);
  const [liveEvents, setLiveEvents] = useState<WorkflowEventItem[]>([]);
  const [decisionNotes, setDecisionNotes] = useState("");
  const [deciding, setDeciding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sseRef = useRef<EventSource | null>(null);

  useEffect(() => {
    apiFetch<{ scenarios: DemoScenario[] }>("/workflows/scenarios")
      .then((res) => setScenarios(res.scenarios))
      .catch(() => undefined);
    return () => {
      sseRef.current?.close();
    };
  }, []);

  const loadWorkflow = useCallback(async (id: string) => {
    const data = await apiFetch<WorkflowDetail>(`/workflows/${id}`);
    setDetail(data);
    setLiveEvents(data.events);
    return data;
  }, []);

  const subscribeEvents = useCallback(
    (wfId: string) => {
      sseRef.current?.close();
      const es = createWorkflowEventSource(wfId);
      if (!es) return;
      sseRef.current = es;
      es.onmessage = (msg) => {
        try {
          const ev = JSON.parse(msg.data) as WorkflowEventItem;
          setLiveEvents((prev) => (prev.some((p) => p.seq === ev.seq) ? prev : [...prev, ev]));
        } catch {
          // ignore
        }
      };
      es.addEventListener("workflow_paused", () => {
        loadWorkflow(wfId).catch(() => undefined);
      });
      es.addEventListener("workflow_finished", () => {
        loadWorkflow(wfId).catch(() => undefined);
        es.close();
      });
      es.onerror = () => {
        es.close();
      };
    },
    [loadWorkflow]
  );

  async function launch(objText: string, sKey?: string) {
    setError(null);
    setLaunching(true);
    try {
      const created = await apiFetch<{ id: string }>("/workflows", {
        method: "POST",
        body: JSON.stringify({
          objective: objText,
          scenario_key: sKey || undefined,
          run_sync: true,
        }),
      });
      await loadWorkflow(created.id);
      subscribeEvents(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to launch workflow.");
    } finally {
      setLaunching(false);
    }
  }

  async function handleApprovalDecision(approvalId: string, decision: "APPROVE" | "REJECT" | "REQUEST_MODIFICATION") {
    if (!detail) return;
    setDeciding(true);
    setError(null);
    try {
      await apiFetch(`/approvals/${approvalId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, notes: decisionNotes }),
      });
      setDecisionNotes("");
      await loadWorkflow(detail.workflow.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit approval decision.");
    } finally {
      setDeciding(false);
    }
  }

  async function handleCancel() {
    if (!detail) return;
    try {
      await apiFetch(`/workflows/${detail.workflow.id}/cancel`, { method: "POST" });
      await loadWorkflow(detail.workflow.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cancel failed.");
    }
  }

  const pendingApproval = detail?.approvals.find((a) => a.status === "PENDING");
  const canApprove = user?.role === "ADMIN" || user?.role === "MANAGER";

  return (
    <RequireAuth>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Autonomous Command Center</h1>
          <p className="mt-1 text-sm text-slate-400">
            Submit a natural-language business objective or launch a full end-to-end demonstration workflow
          </p>
        </div>

        {/* Scenario Cards */}
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {scenarios.map((sc) => (
            <button
              key={sc.key}
              type="button"
              onClick={() => {
                setObjective(sc.objective);
                setScenarioKey(sc.key);
              }}
              className={`aegis-card-hover p-4 text-left ${
                scenarioKey === sc.key ? "border-blue-500/70 bg-navy-850" : ""
              }`}
            >
              <div className="text-xs font-semibold text-blue-400">{sc.key.replace("_", " ").toUpperCase()}</div>
              <div className="mt-1 text-sm font-semibold text-white">{sc.title}</div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{sc.description}</p>
            </button>
          ))}
        </div>

        {/* Launch Form */}
        <div className="aegis-card p-5">
          <label className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
            <Terminal className="h-3.5 w-3.5 text-blue-400" />
            Business Objective
          </label>
          <textarea
            className="aegis-input min-h-[84px] resize-y"
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
            placeholder='e.g., "Investigate why operational expenses increased this month, identify the main contributors and recommend corrective actions."'
          />
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <span className="text-xs text-slate-400">
              Dynamic LangGraph DAG planner selects agents, parallelizes retrieval, validates evidence, and enforces HITL gates.
            </span>
            <div className="flex items-center gap-2">
              {detail && ["PENDING", "PLANNING", "RUNNING", "WAITING_APPROVAL"].includes(detail.workflow.status) && (
                <button type="button" onClick={handleCancel} className="aegis-btn-secondary text-rose-300">
                  <Square className="h-3.5 w-3.5" />
                  Cancel
                </button>
              )}
              <button
                type="button"
                disabled={launching || objective.trim().length < 8}
                onClick={() => launch(objective, scenarioKey)}
                className="aegis-btn-primary"
              >
                <Play className="h-4 w-4" />
                {launching ? "Executing DAG..." : "Execute Objective"}
              </button>
            </div>
          </div>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
            {error}
          </div>
        )}

        {detail && (
          <div className="space-y-6">
            {/* Header Strip */}
            <div className="aegis-card flex flex-wrap items-center justify-between gap-4 p-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <h2 className="text-base font-semibold text-white">{detail.workflow.title}</h2>
                  <StatusBadge status={detail.workflow.status} />
                </div>
                <div className="mt-1 font-mono text-xs text-slate-400">
                  ID: {detail.workflow.id.slice(0, 8)} · Provider: {detail.workflow.provider_used}/{detail.workflow.model_used} · Checkpoints: {detail.checkpoints.length} · Tools: {detail.tool_executions.length}
                </div>
              </div>
              <div className="text-right font-mono text-xs text-slate-300">
                <div>{formatMs(detail.workflow.duration_ms)}</div>
                <div className="text-slate-400">
                  {detail.workflow.total_tokens_in + detail.workflow.total_tokens_out} tokens
                </div>
              </div>
            </div>

            {/* HITL Approval Banner */}
            {pendingApproval && (
              <div className="rounded-xl border border-amber-500/50 bg-amber-500/10 p-5">
                <div className="flex items-start justify-between gap-4">
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2 text-sm font-semibold text-amber-300">
                      <ShieldAlert className="h-5 w-5" />
                      Human-in-the-Loop Approval Required
                      <StatusBadge status={pendingApproval.risk_level} />
                    </div>
                    <div className="text-base font-semibold text-white">{pendingApproval.title}</div>
                    <p className="text-xs leading-relaxed text-slate-200">
                      {pendingApproval.business_justification}
                    </p>
                    <ul className="mt-2 space-y-1 text-xs text-slate-300">
                      {pendingApproval.supporting_evidence.map((ev, i) => (
                        <li key={i}>• {ev}</li>
                      ))}
                    </ul>
                    <div className="pt-1 text-xs text-amber-200">
                      <strong>Expected Impact:</strong> {pendingApproval.expected_impact}
                    </div>
                  </div>
                </div>

                {canApprove ? (
                  <div className="mt-4 flex flex-col gap-3 border-t border-amber-500/20 pt-4 sm:flex-row sm:items-center">
                    <input
                      className="aegis-input flex-1"
                      placeholder="Decision notes for immutable audit log..."
                      value={decisionNotes}
                      onChange={(e) => setDecisionNotes(e.target.value)}
                    />
                    <div className="flex gap-2">
                      <button
                        disabled={deciding}
                        onClick={() => handleApprovalDecision(pendingApproval.id, "APPROVE")}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                      >
                        <CheckCircle2 className="h-4 w-4" />
                        Approve &amp; Resume
                      </button>
                      <button
                        disabled={deciding}
                        onClick={() => handleApprovalDecision(pendingApproval.id, "REJECT")}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
                      >
                        <XCircle className="h-4 w-4" />
                        Reject
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="mt-3 text-xs text-amber-200">
                    Your role (<strong>{user?.role}</strong>) is read-only for approvals. Sign in as MANAGER or ADMIN to decide.
                  </div>
                )}
              </div>
            )}

            {/* React Flow Execution Visualizer */}
            <div className="space-y-2">
              <h3 className="text-sm font-semibold text-white">
                Live Execution Graph (Click any node to inspect evidence &amp; tools)
              </h3>
              <WorkflowGraph nodes={detail.graph.nodes} edges={detail.graph.edges} />
            </div>

            {/* Final Report */}
            {detail.workflow.final_result?.executive_summary && (
              <div className="aegis-card space-y-4 p-6">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-semibold text-white">
                    {detail.workflow.final_result.title || "Executive Report"}
                  </h3>
                  <StatusBadge status="COMPLETED" />
                </div>
                <p className="text-sm leading-relaxed text-slate-200">
                  {detail.workflow.final_result.executive_summary}
                </p>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  <div className="rounded-lg border border-navy-700 bg-navy-950 p-4">
                    <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-emerald-400">
                      Verified Facts
                    </div>
                    <ul className="space-y-1.5 text-xs text-slate-300">
                      {(detail.workflow.final_result.facts || []).map((f, i) => (
                        <li key={i}>• {f}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="rounded-lg border border-navy-700 bg-navy-950 p-4">
                    <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-amber-400">
                      Assumptions
                    </div>
                    <ul className="space-y-1.5 text-xs text-slate-300">
                      {(detail.workflow.final_result.assumptions || []).map((a, i) => (
                        <li key={i}>• {a}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="rounded-lg border border-navy-700 bg-navy-950 p-4">
                    <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-blue-400">
                      Recommendations
                    </div>
                    <ul className="space-y-1.5 text-xs text-slate-300">
                      {(detail.workflow.final_result.recommendations || []).map((r, i) => (
                        <li key={i}>• {r}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            )}

            {/* Events & Tool Calls */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="aegis-card p-5">
                <h3 className="mb-3 text-sm font-semibold text-white">Event Timeline ({liveEvents.length})</h3>
                <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                  {liveEvents.map((ev) => (
                    <div
                      key={ev.seq}
                      className="rounded-lg border border-navy-800 bg-navy-950/70 px-3 py-2 text-xs"
                    >
                      <div className="flex items-center justify-between text-[10px] text-slate-400">
                        <span className="font-mono text-blue-400">
                          #{ev.seq} {ev.event_type}
                        </span>
                        <span>{ev.agent_name || "Orchestrator"}</span>
                      </div>
                      <div className="mt-0.5 text-slate-200">{ev.message}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="aegis-card p-5">
                <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
                  <Wrench className="h-4 w-4 text-cyan-400" />
                  Controlled Tool Executions ({detail.tool_executions.length})
                </h3>
                <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                  {detail.tool_executions.map((te) => (
                    <div
                      key={te.id}
                      className="rounded-lg border border-navy-800 bg-navy-950/70 px-3 py-2 text-xs"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-semibold text-cyan-300">{te.tool_name}</span>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[10px] text-slate-400">{formatMs(te.duration_ms)}</span>
                          <StatusBadge status={te.status} className="px-2 py-0 text-[9px]" />
                        </div>
                      </div>
                      <div className="mt-0.5 text-[11px] text-slate-400">Called by {te.agent_name}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </RequireAuth>
  );
}
