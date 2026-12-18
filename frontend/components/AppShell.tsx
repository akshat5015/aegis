"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bot,
  BookOpen,
  Cpu,
  History,
  LayoutDashboard,
  LogOut,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { useAuth } from "./AuthContext";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/command", label: "Command Center", icon: Terminal },
  { href: "/approvals", label: "Approval Center", icon: ShieldCheck },
  { href: "/agents", label: "Agent Observatory", icon: Bot },
  { href: "/knowledge", label: "Knowledge Base", icon: BookOpen },
  { href: "/history", label: "Workflow History", icon: History },
  { href: "/analytics", label: "Analytics & Evals", icon: BarChart3 },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { user, health, logout } = useAuth();

  if (pathname === "/login") {
    return <>{children}</>;
  }

  return (
    <div className="flex min-h-screen bg-navy-950 text-slate-100">
      {/* Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 flex w-64 flex-col border-r border-navy-800 bg-navy-900/95">
        <div className="flex h-16 items-center gap-3 border-b border-navy-800 px-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-blue-600 to-violet-600 shadow-lg shadow-blue-900/40">
            <Cpu className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-wider text-white">AEGIS</div>
            <div className="text-[10px] font-medium tracking-wide text-slate-400">
              Enterprise Operations AI
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition",
                  active
                    ? "bg-gradient-to-r from-blue-600/20 to-violet-600/15 text-blue-300 border border-blue-500/30"
                    : "text-slate-400 hover:bg-navy-850 hover:text-slate-100 border border-transparent"
                )}
              >
                <Icon className={cn("h-4 w-4", active ? "text-blue-400" : "text-slate-500")} />
                {item.label}
              </Link>
            );
          })}
        </nav>

        {/* System Status Footer */}
        <div className="border-t border-navy-800 p-4 space-y-3">
          {health && (
            <div className="rounded-lg border border-navy-700 bg-navy-950 p-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 font-medium text-slate-300">
                  <Activity className="h-3.5 w-3.5 text-emerald-400" />
                  {health.mode === "demo" ? "DEMO MODE" : "LOCAL LLM MODE"}
                </span>
                <span
                  className={cn(
                    "h-2 w-2 rounded-full",
                    health.status === "ok" ? "bg-emerald-400" : "bg-amber-400"
                  )}
                />
              </div>
              <div className="mt-1 truncate font-mono text-[10px] text-slate-400">
                {health.llm.configured_model} · {health.database.dialect}
              </div>
            </div>
          )}

          {user && (
            <div className="flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="truncate text-xs font-semibold text-slate-200">{user.full_name}</div>
                <div className="flex items-center gap-1.5 text-[10px] text-slate-400">
                  <span className="rounded bg-blue-500/15 px-1.5 py-0.5 font-semibold text-blue-300">
                    {user.role}
                  </span>
                  <span className="truncate">{user.email}</span>
                </div>
              </div>
              <button
                onClick={logout}
                title="Sign out"
                className="rounded-lg p-1.5 text-slate-400 transition hover:bg-navy-800 hover:text-rose-300"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <main className="ml-64 flex-1 min-w-0">
        {health?.mode === "demo" && (
          <div className="flex items-center justify-between border-b border-amber-500/20 bg-amber-500/10 px-8 py-1.5 text-xs text-amber-200">
            <span>
              <strong>Demo Mode Active:</strong> Planning &amp; text formatting use deterministic fixtures.
              Database records, Python math, tool execution, HITL approvals, and audit logs are 100% live.
            </span>
            <span className="font-mono text-[10px] text-amber-300">No paid API required</span>
          </div>
        )}
        <div className="mx-auto max-w-7xl p-6 lg:p-8">{children}</div>
      </main>
    </div>
  );
}
