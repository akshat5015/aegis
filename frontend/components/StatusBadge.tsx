"use client";

import { cn } from "@/lib/utils";

const STATUS_STYLES: Record<string, string> = {
  COMPLETED: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  APPROVED: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  SUCCESS: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  INDEXED: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  RUNNING: "border-blue-500/40 bg-blue-500/15 text-blue-300",
  PLANNING: "border-indigo-500/40 bg-indigo-500/15 text-indigo-300",
  WAITING_APPROVAL: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  PENDING: "border-slate-500/40 bg-slate-500/15 text-slate-300",
  IDLE: "border-slate-600/40 bg-slate-600/15 text-slate-400",
  RETRYING: "border-orange-500/40 bg-orange-500/15 text-orange-300",
  MODIFICATION_REQUESTED: "border-orange-500/40 bg-orange-500/15 text-orange-300",
  FAILED: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  REJECTED: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  DENIED: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  CANCELLED: "border-slate-500/40 bg-slate-500/15 text-slate-400",
  LOW: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  MEDIUM: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  HIGH: "border-orange-500/40 bg-orange-500/15 text-orange-300",
  CRITICAL: "border-rose-500/40 bg-rose-500/15 text-rose-300",
};

export function StatusBadge({ status, className }: { status: string; className?: string }) {
  const key = (status || "PENDING").toUpperCase();
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide",
        STATUS_STYLES[key] || "border-slate-600 bg-slate-700/40 text-slate-300",
        className
      )}
    >
      {key.replaceAll("_", " ")}
    </span>
  );
}
