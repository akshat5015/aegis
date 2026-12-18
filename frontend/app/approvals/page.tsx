"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Edit3, ShieldCheck, XCircle } from "lucide-react";
import { RequireAuth } from "@/components/RequireAuth";
import { StatusBadge } from "@/components/StatusBadge";
import { useAuth } from "@/components/AuthContext";
import { apiFetch } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { ApprovalItem } from "@/types/aegis";

export default function ApprovalsPage() {
  const { user } = useAuth();
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [notesMap, setNotesMap] = useState<Record<string, string>>({});
  const [filter, setFilter] = useState<string>("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const q = filter ? `?status=${filter}` : "";
    const res = await apiFetch<{ approvals: ApprovalItem[] }>(`/approvals${q}`);
    setApprovals(res.approvals);
  }, [filter]);

  useEffect(() => {
    load().catch((err) => setError(err instanceof Error ? err.message : "Failed to load approvals."));
  }, [load]);

  async function decide(id: string, decision: "APPROVE" | "REJECT" | "REQUEST_MODIFICATION") {
    setBusyId(id);
    setError(null);
    try {
      await apiFetch(`/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, notes: notesMap[id] || "" }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Decision failed.");
    } finally {
      setBusyId(null);
    }
  }

  const canDecide = user?.role === "ADMIN" || user?.role === "MANAGER";

  return (
    <RequireAuth>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">Approval Center</h1>
            <p className="mt-1 text-sm text-slate-400">
              Review, approve, reject, or request modification on sensitive autonomous action proposals
            </p>
          </div>
          <div className="flex gap-1.5 rounded-lg border border-navy-700 bg-navy-900 p-1 text-xs">
            {["", "PENDING", "APPROVED", "REJECTED"].map((st) => (
              <button
                key={st || "ALL"}
                onClick={() => setFilter(st)}
                className={`rounded-md px-3 py-1.5 font-medium transition ${
                  filter === st ? "bg-blue-600/20 text-blue-300" : "text-slate-400 hover:text-white"
                }`}
              >
                {st || "All"}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
            {error}
          </div>
        )}

        {approvals.length === 0 ? (
          <div className="aegis-card p-10 text-center text-sm text-slate-400">
            <ShieldCheck className="mx-auto mb-3 h-8 w-8 text-slate-600" />
            No approval requests match the current filter.
          </div>
        ) : (
          <div className="space-y-4">
            {approvals.map((a) => {
              const isPending = a.status === "PENDING" || a.status === "MODIFICATION_REQUESTED";
              return (
                <div key={a.id} className="aegis-card p-5 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-base font-semibold text-white">{a.title}</h3>
                        <StatusBadge status={a.status} />
                        <StatusBadge status={a.risk_level} />
                      </div>
                      <div className="mt-1 text-xs text-slate-400">
                        Agent: <span className="text-blue-300">{a.responsible_agent}</span> · Action:{" "}
                        <span className="font-mono text-cyan-300">{a.action_type}</span> · {formatDate(a.created_at)}
                        {a.workflow_id && (
                          <>
                            {" "}·{" "}
                            <Link href={`/history/${a.workflow_id}`} className="text-blue-400 hover:underline">
                              Inspect Workflow →
                            </Link>
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  <p className="text-sm text-slate-200">{a.business_justification}</p>

                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div className="rounded-lg border border-navy-800 bg-navy-950 p-3">
                      <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Supporting Evidence
                      </div>
                      <ul className="space-y-1 text-xs text-slate-300">
                        {a.supporting_evidence.map((ev, i) => (
                          <li key={i}>• {ev}</li>
                        ))}
                      </ul>
                    </div>
                    <div className="rounded-lg border border-navy-800 bg-navy-950 p-3">
                      <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Expected Impact &amp; Proposed Payload
                      </div>
                      <p className="mb-2 text-xs text-amber-200">{a.expected_impact}</p>
                      <pre className="max-h-28 overflow-auto font-mono text-[10px] text-slate-400">
                        {JSON.stringify(a.proposed_action, null, 2)}
                      </pre>
                    </div>
                  </div>

                  {a.verification && (
                    <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
                      <strong>Execution Verification:</strong>{" "}
                      <span className="font-mono text-[11px]">{JSON.stringify(a.verification)}</span>
                    </div>
                  )}

                  {isPending && (
                    canDecide ? (
                      <div className="flex flex-col gap-3 border-t border-navy-800 pt-4 sm:flex-row sm:items-center">
                        <input
                          className="aegis-input flex-1"
                          placeholder="Add approval or modification notes..."
                          value={notesMap[a.id] || ""}
                          onChange={(e) => setNotesMap((prev) => ({ ...prev, [a.id]: e.target.value }))}
                        />
                        <div className="flex flex-wrap gap-2">
                          <button
                            disabled={busyId === a.id}
                            onClick={() => decide(a.id, "APPROVE")}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                          >
                            <CheckCircle2 className="h-4 w-4" /> Approve
                          </button>
                          <button
                            disabled={busyId === a.id}
                            onClick={() => decide(a.id, "REQUEST_MODIFICATION")}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-500 disabled:opacity-50"
                          >
                            <Edit3 className="h-4 w-4" /> Modify
                          </button>
                          <button
                            disabled={busyId === a.id}
                            onClick={() => decide(a.id, "REJECT")}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
                          >
                            <XCircle className="h-4 w-4" /> Reject
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="border-t border-navy-800 pt-3 text-xs text-slate-400">
                        Authorization required: only MANAGER or ADMIN roles can execute approval decisions.
                      </div>
                    )
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </RequireAuth>
  );
}
