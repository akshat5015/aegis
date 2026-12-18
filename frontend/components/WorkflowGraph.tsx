"use client";

import React, { useMemo, useState } from "react";
import {
  Background,
  Controls,
  Handle,
  MiniMap,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Bot, CheckCircle2, FileText, GitBranch, ShieldAlert, X } from "lucide-react";
import type { GraphEdgePayload, GraphNodePayload } from "@/types/aegis";
import { cn, formatMs } from "@/lib/utils";
import { StatusBadge } from "./StatusBadge";

type FlowData = GraphNodePayload["data"];

function AegisNode({ data }: NodeProps<Node<FlowData>>) {
  const statusBorder =
    data.status === "COMPLETED"
      ? "border-emerald-500/60"
      : data.status === "RUNNING"
      ? "border-blue-500 shadow-[0_0_20px_rgba(59,130,246,0.3)]"
      : data.status === "WAITING_APPROVAL"
      ? "border-amber-500 shadow-[0_0_20px_rgba(245,158,11,0.28)]"
      : data.status === "FAILED"
      ? "border-rose-500"
      : "border-navy-600";

  const Icon =
    data.node_type === "approval"
      ? ShieldAlert
      : data.node_type === "report"
      ? FileText
      : data.node_type === "verification"
      ? CheckCircle2
      : data.node_type === "plan"
      ? GitBranch
      : Bot;

  return (
    <div
      className={cn(
        "w-[235px] rounded-xl border bg-navy-900/95 p-3 text-left shadow-lg transition hover:border-accent-blue",
        statusBorder
      )}
    >
      <Handle type="target" position={Position.Left} className="!h-2.5 !w-2.5 !bg-accent-blue" />
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          <Icon className="h-3.5 w-3.5 text-blue-400" />
          <span className="truncate">{data.agent_name}</span>
        </div>
        <StatusBadge status={data.status} className="px-2 py-0 text-[9px]" />
      </div>
      <div className="text-xs font-semibold leading-snug text-slate-100">{data.label}</div>
      {data.duration_ms ? (
        <div className="mt-1.5 font-mono text-[10px] text-slate-400">
          {formatMs(data.duration_ms)}
          {data.retries ? ` · ${data.retries} retry` : ""}
        </div>
      ) : null}
      <Handle type="source" position={Position.Right} className="!h-2.5 !w-2.5 !bg-accent-violet" />
    </div>
  );
}

const nodeTypes = {
  plan: AegisNode,
  agent: AegisNode,
  approval: AegisNode,
  verification: AegisNode,
  report: AegisNode,
};

export function WorkflowGraph({
  nodes,
  edges,
}: {
  nodes: GraphNodePayload[];
  edges: GraphEdgePayload[];
}) {
  const [selected, setSelected] = useState<FlowData | null>(null);

  const { flowNodes, flowEdges } = useMemo(() => {
    // Group by wave_index to lay out parallel branches cleanly left-to-right
    const byWave = new Map<number, GraphNodePayload[]>();
    for (const n of nodes) {
      const w = n.wave_index ?? 0;
      if (!byWave.has(w)) byWave.set(w, []);
      byWave.get(w)!.push(n);
    }
    const sortedWaves = Array.from(byWave.keys()).sort((a, b) => a - b);

    const laidOut: Node<FlowData>[] = [];
    sortedWaves.forEach((w, colIdx) => {
      const group = byWave.get(w)!;
      const totalH = (group.length - 1) * 125;
      group.forEach((gn, rowIdx) => {
        laidOut.push({
          id: gn.id,
          type: gn.type in nodeTypes ? gn.type : "agent",
          position: { x: colIdx * 290, y: 200 + rowIdx * 125 - totalH / 2 },
          data: gn.data,
        });
      });
    });

    const nodeStatusMap = new Map(nodes.map((n) => [n.id, n.data.status]));
    const styledEdges: Edge[] = edges.map((e) => {
      const srcStatus = nodeStatusMap.get(e.source);
      const active = srcStatus === "COMPLETED";
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        animated: srcStatus === "RUNNING",
        style: {
          stroke: active ? "#3b82f6" : "#324463",
          strokeWidth: active ? 2 : 1.5,
        },
      };
    });

    return { flowNodes: laidOut, flowEdges: styledEdges };
  }, [nodes, edges]);

  return (
    <div className="relative h-[440px] w-full overflow-hidden rounded-xl border border-navy-700 bg-navy-950">
      <ReactFlow
        nodes={flowNodes}
        edges={flowEdges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.22 }}
        onNodeClick={(_, node) => setSelected(node.data as FlowData)}
      >
        <Background color="#1e293b" gap={20} size={1} />
        <Controls />
        <MiniMap nodeColor="#3b82f6" maskColor="rgba(7, 11, 20, 0.78)" />
      </ReactFlow>

      {selected && (
        <div className="absolute right-3 top-3 z-20 w-80 max-h-[410px] overflow-y-auto rounded-xl border border-navy-600 bg-navy-900/95 p-4 shadow-2xl">
          <div className="mb-2 flex items-start justify-between gap-2">
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-blue-400">
                {selected.agent_name}
              </div>
              <h4 className="text-sm font-semibold text-white">{selected.label}</h4>
            </div>
            <button
              onClick={() => setSelected(null)}
              className="rounded p-1 text-slate-400 hover:bg-navy-800 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="mb-3 flex items-center gap-2">
            <StatusBadge status={selected.status} />
            {selected.duration_ms ? (
              <span className="font-mono text-xs text-slate-400">{formatMs(selected.duration_ms)}</span>
            ) : null}
          </div>
          {selected.description && (
            <p className="mb-3 text-xs text-slate-300">{selected.description}</p>
          )}
          {selected.summary && (
            <div className="mb-3 rounded-lg border border-navy-700 bg-navy-950 p-2.5">
              <div className="mb-1 text-[10px] font-semibold uppercase text-slate-400">
                Decision Summary
              </div>
              <p className="text-xs leading-relaxed text-slate-200">{selected.summary}</p>
            </div>
          )}
          {selected.evidence && selected.evidence.length > 0 && (
            <div className="mb-3">
              <div className="mb-1 text-[10px] font-semibold uppercase text-slate-400">
                Evidence
              </div>
              <ul className="space-y-1 text-xs text-slate-300">
                {selected.evidence.map((ev, i) => (
                  <li key={i} className="rounded bg-navy-950/70 px-2 py-1">
                    {ev}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {selected.allowed_tools && selected.allowed_tools.length > 0 && (
            <div>
              <div className="mb-1 text-[10px] font-semibold uppercase text-slate-400">
                Authorized Tools
              </div>
              <div className="flex flex-wrap gap-1">
                {selected.allowed_tools.map((tl) => (
                  <span
                    key={tl}
                    className="rounded border border-navy-700 bg-navy-950 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300"
                  >
                    {tl}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
