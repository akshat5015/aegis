"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Cpu, Lock, ShieldCheck } from "lucide-react";
import { useAuth } from "@/components/AuthContext";

export default function LoginPage() {
  const router = useRouter();
  const { login, register, health } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("admin@aegis.local");
  const [password, setPassword] = useState("AegisAdmin!2026");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, fullName, password);
      }
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  }

  function fillDemoAccount(roleEmail: string, rolePass: string) {
    setMode("login");
    setEmail(roleEmail);
    setPassword(rolePass);
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-navy-950 px-4">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-violet-600 shadow-lg shadow-blue-900/50">
            <Cpu className="h-6 w-6 text-white" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white">AEGIS Operations Console</h1>
          <p className="mt-1.5 text-sm text-slate-400">
            Autonomous Enterprise Intelligence powered by open-weight local models
          </p>
        </div>

        <div className="aegis-card p-6">
          <div className="mb-5 flex rounded-lg border border-navy-700 bg-navy-950 p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => setMode("login")}
              className={`flex-1 rounded-md py-1.5 transition ${
                mode === "login" ? "bg-navy-800 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode("register")}
              className={`flex-1 rounded-md py-1.5 transition ${
                mode === "register" ? "bg-navy-800 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Create Analyst Account
            </button>
          </div>

          <form onSubmit={onSubmit} className="space-y-4">
            {mode === "register" && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">Full Name</label>
                <input
                  className="aegis-input"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                  placeholder="Jordan Rivera"
                />
              </div>
            )}
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Work Email</label>
              <input
                className="aegis-input"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                placeholder="admin@aegis.local"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Password</label>
              <input
                className="aegis-input"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                placeholder="••••••••••••"
              />
            </div>

            {error && (
              <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {error}
              </div>
            )}

            <button type="submit" disabled={busy} className="aegis-btn-primary w-full py-2.5">
              <Lock className="h-4 w-4" />
              {busy ? "Authenticating..." : mode === "login" ? "Sign In" : "Register Account"}
            </button>
          </form>

          {mode === "login" && (
            <div className="mt-5 border-t border-navy-800 pt-4">
              <div className="mb-2 flex items-center gap-1.5 text-[11px] font-medium text-slate-400">
                <ShieldCheck className="h-3.5 w-3.5 text-blue-400" />
                Local Development Demo Accounts
              </div>
              <div className="grid grid-cols-3 gap-2">
                <button
                  type="button"
                  onClick={() => fillDemoAccount("admin@aegis.local", "AegisAdmin!2026")}
                  className="rounded-lg border border-navy-700 bg-navy-950 px-2 py-1.5 text-[11px] font-medium text-blue-300 hover:border-blue-500/50"
                >
                  Admin
                </button>
                <button
                  type="button"
                  onClick={() => fillDemoAccount("manager@aegis.local", "AegisManager!2026")}
                  className="rounded-lg border border-navy-700 bg-navy-950 px-2 py-1.5 text-[11px] font-medium text-violet-300 hover:border-violet-500/50"
                >
                  Manager
                </button>
                <button
                  type="button"
                  onClick={() => fillDemoAccount("analyst@aegis.local", "AegisAnalyst!2026")}
                  className="rounded-lg border border-navy-700 bg-navy-950 px-2 py-1.5 text-[11px] font-medium text-slate-300 hover:border-slate-500"
                >
                  Analyst
                </button>
              </div>
            </div>
          )}
        </div>

        {health && (
          <div className="text-center text-xs text-slate-500">
            Backend online · Mode: <span className="text-slate-300">{health.mode.toUpperCase()}</span> · Model:{" "}
            <span className="font-mono text-slate-300">{health.llm.configured_model}</span>
          </div>
        )}
      </div>
    </div>
  );
}
