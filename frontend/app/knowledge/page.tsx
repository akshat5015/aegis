"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BookOpen, Search, Upload } from "lucide-react";
import { RequireAuth } from "@/components/RequireAuth";
import { StatusBadge } from "@/components/StatusBadge";
import { apiFetch } from "@/lib/api";

interface DocItem {
  id: string;
  title: string;
  filename: string;
  doc_type: string;
  status: string;
  chunk_count: number;
  embedding_model: string;
  created_at: string;
}

interface SearchChunk {
  chunk_id: string;
  title: string;
  doc_type: string;
  content: string;
  relevance_score: number;
  trust_level: string;
}

export default function KnowledgeBasePage() {
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [embedder, setEmbedder] = useState<{ provider: string; model: string; is_neural: boolean } | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [docType, setDocType] = useState("POLICY");
  const [uploading, setUploading] = useState(false);
  const [query, setQuery] = useState("");
  const [chunks, setChunks] = useState<SearchChunk[]>([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await apiFetch<{
      documents: DocItem[];
      embedding_backend: { provider: string; model: string; is_neural: boolean };
    }>("/knowledge/documents");
    setDocs(res.documents);
    setEmbedder(res.embedding_backend);
  }, []);

  useEffect(() => {
    load().catch(() => undefined);
  }, [load]);

  async function onUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("title", title || file.name);
      fd.append("doc_type", docType);
      await apiFetch("/knowledge/upload", { method: "POST", body: fd });
      setFile(null);
      setTitle("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function onSearch(e: React.FormEvent) {
    e.preventDefault();
    if (query.trim().length < 2) return;
    setSearching(true);
    setError(null);
    try {
      const res = await apiFetch<{ chunks: SearchChunk[] }>("/knowledge/search", {
        method: "POST",
        body: JSON.stringify({ query, top_k: 5 }),
      });
      setChunks(res.chunks);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setSearching(false);
    }
  }

  return (
    <RequireAuth>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white">Knowledge Base (Local RAG)</h1>
            <p className="mt-1 text-sm text-slate-400">
              Ingest PDF, TXT, Markdown, and DOCX documents using local embeddings and pgvector retrieval
            </p>
          </div>
          {embedder && (
            <div className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-2 text-xs">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">Embedding Backend</div>
              <div className="font-mono text-cyan-300">
                {embedder.model} ({embedder.is_neural ? "neural" : "local-hash-fallback"})
              </div>
            </div>
          )}
        </div>

        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Upload */}
          <form onSubmit={onUpload} className="aegis-card space-y-4 p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Upload className="h-4 w-4 text-blue-400" /> Upload Enterprise Document
            </h2>
            <input
              className="aegis-input"
              placeholder="Document title (optional)"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
            <div className="grid grid-cols-2 gap-3">
              <select
                className="aegis-input"
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
              >
                <option value="POLICY">POLICY</option>
                <option value="RUNBOOK">RUNBOOK</option>
                <option value="SOP">SOP</option>
                <option value="REPORT">REPORT</option>
                <option value="GENERAL">GENERAL</option>
              </select>
              <input
                type="file"
                accept=".pdf,.txt,.md,.docx"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="block w-full text-xs text-slate-400 file:mr-3 file:rounded-lg file:border-0 file:bg-navy-800 file:px-3 file:py-2 file:text-xs file:font-medium file:text-slate-200 hover:file:bg-navy-700"
              />
            </div>
            <button type="submit" disabled={!file || uploading} className="aegis-btn-primary">
              {uploading ? "Extracting & Embedding..." : "Ingest Document"}
            </button>
          </form>

          {/* Search */}
          <form onSubmit={onSearch} className="aegis-card space-y-4 p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Search className="h-4 w-4 text-violet-400" /> Semantic Retrieval Test
            </h2>
            <input
              className="aegis-input"
              placeholder="e.g., purchase order approval threshold or API latency runbook"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <button type="submit" disabled={searching} className="aegis-btn-secondary">
              {searching ? "Searching..." : "Search Vector Store"}
            </button>
            {chunks.length > 0 && (
              <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                {chunks.map((c) => (
                  <div key={c.chunk_id} className="rounded-lg border border-navy-700 bg-navy-950 p-3 text-xs">
                    <div className="mb-1 flex items-center justify-between gap-2">
                      <span className="font-semibold text-blue-300">{c.title}</span>
                      <span className="font-mono text-[10px] text-emerald-400">
                        score {c.relevance_score.toFixed(3)}
                      </span>
                    </div>
                    <p className="line-clamp-3 text-slate-300">{c.content}</p>
                  </div>
                ))}
              </div>
            )}
          </form>
        </div>

        {/* Document Catalog */}
        <div className="aegis-card p-5">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
            <BookOpen className="h-4 w-4 text-blue-400" /> Indexed Documents ({docs.length})
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-navy-800 text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-4">Title</th>
                  <th className="py-2 pr-4">Type</th>
                  <th className="py-2 pr-4">Chunks</th>
                  <th className="py-2 pr-4">Embedding Model</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-800/70">
                {docs.map((d) => (
                  <tr key={d.id}>
                    <td className="py-2.5 pr-4 font-medium text-slate-100">
                      {d.title}
                      <div className="font-mono text-[10px] text-slate-500">{d.filename}</div>
                    </td>
                    <td className="py-2.5 pr-4 text-slate-300">{d.doc_type}</td>
                    <td className="py-2.5 pr-4 font-mono text-slate-300">{d.chunk_count}</td>
                    <td className="py-2.5 pr-4 font-mono text-[11px] text-cyan-300">{d.embedding_model}</td>
                    <td className="py-2.5">
                      <StatusBadge status={d.status} />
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
