"use client";
import { useMemo, useEffect, useState, useCallback } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  type Edge,
  type Node,
  type NodeProps,
  Handle,
  Position,
  ReactFlowProvider,
  useReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  Crown,
  ShieldAlert,
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Database,
  User,
  Tag,
  X,
} from "lucide-react";
import type {
  InvestigationType,
  LineageEdge as ApiEdge,
  LineageGraph as ApiGraph,
  LineageNode as ApiNode,
} from "@/lib/types";
import { cn, initialsFor, leafName } from "@/lib/utils";

type NodeData = ApiNode & { mode: InvestigationType } & Record<string, unknown>;

function NodeView({ data }: NodeProps<Node<NodeData>>) {
  const isCritical = data.criticality === "critical" || data.suspect;
  const isImportant = data.criticality === "important";
  const isNormal = data.criticality === "normal";

  const ringColor = data.suspect
    ? "ring-2 ring-[var(--critical)] ring-offset-2 ring-offset-[var(--bg)]"
    : data.is_target
      ? "ring-2 ring-[var(--accent)] ring-offset-2 ring-offset-[var(--bg)]"
      : "";

  const dotColor = data.suspect
    ? "bg-critical"
    : isCritical
      ? "bg-critical"
      : isImportant
        ? "bg-important"
        : isNormal
          ? "bg-normal"
          : "bg-elev-2";

  return (
    <div
      className={cn(
        "min-w-[200px] max-w-[240px] rounded-lg bg-elev border-2 px-3 py-2.5 shadow-md cursor-pointer",
        data.is_target ? "border-[var(--accent)]" : "border-strong",
        data.suspect && "border-[var(--critical)] shadow-[0_0_18px_rgba(239,68,68,0.35)]",
        ringColor,
        "hover:bg-elev-2 transition-colors",
      )}
    >
      <Handle type="target" position={Position.Left} className="!bg-transparent !border-0" />
      <Handle type="source" position={Position.Right} className="!bg-transparent !border-0" />
      <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-dim">
        <Database className="h-3 w-3" />
        {data.entity_type}
        {data.tier && (
          <span className="ml-auto text-accent normal-case tracking-normal">
            {data.tier}
          </span>
        )}
      </div>
      <div className="mt-0.5 text-[13px] font-medium text-foreground truncate">
        {data.name}
      </div>
      <div className="mt-0.5 text-[10px] text-muted font-mono truncate" title={data.fqn}>
        {data.service ?? leafName(data.fqn)}
      </div>
      <div className="mt-2 flex items-center justify-between gap-1.5">
        <div className="flex items-center gap-1">
          <span className={cn("h-1.5 w-1.5 rounded-full", dotColor)} />
          <span className="text-[10px] text-dim">
            {data.is_target
              ? "target"
              : data.suspect
                ? "suspect"
                : data.criticality ?? ""}
          </span>
        </div>
        {data.owner && (
          <div className="flex items-center gap-1 text-[10px] text-dim">
            <span
              className="h-4 w-4 rounded-full bg-elev-2 border border-strong text-[8px] flex items-center justify-center"
              title={data.owner}
            >
              {initialsFor(data.owner)}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}

const nodeTypes = { lh: NodeView };

function layout(graph: ApiGraph): { nodes: Node<NodeData>[]; edges: Edge[] } {
  // Simple BFS-based layered layout: target node anchored, upstream to the left,
  // downstream to the right. We treat any edge whose source is "upstream" of target
  // as left-going, downstream as right.
  const target = graph.nodes.find((n) => n.is_target);
  const targetId = target?.id;

  // Build adjacency for both directions
  const upParents: Record<string, string[]> = {};
  const downChildren: Record<string, string[]> = {};
  for (const e of graph.edges) {
    if (e.label === "up") {
      // Upstream edge: in the API, fromEntity is the upstream parent.
      upParents[e.target] = upParents[e.target] || [];
      upParents[e.target].push(e.source);
    } else {
      downChildren[e.source] = downChildren[e.source] || [];
      downChildren[e.source].push(e.target);
    }
  }

  // Assign layers: target=0, upstream parents at -1, -2..., downstream at +1, +2...
  const layer = new Map<string, number>();
  if (targetId) {
    layer.set(targetId, 0);
    let queue = [targetId];
    while (queue.length) {
      const next: string[] = [];
      for (const cur of queue) {
        for (const p of upParents[cur] || []) {
          if (!layer.has(p)) {
            layer.set(p, (layer.get(cur) ?? 0) - 1);
            next.push(p);
          }
        }
      }
      queue = next;
    }
    queue = [targetId];
    while (queue.length) {
      const next: string[] = [];
      for (const cur of queue) {
        for (const c of downChildren[cur] || []) {
          if (!layer.has(c)) {
            layer.set(c, (layer.get(cur) ?? 0) + 1);
            next.push(c);
          }
        }
      }
      queue = next;
    }
  }
  // Anyone unplaced → put at layer 0 to the side
  for (const n of graph.nodes) if (!layer.has(n.id)) layer.set(n.id, 0);

  // Group by layer for vertical stacking
  const byLayer: Record<number, ApiNode[]> = {};
  for (const n of graph.nodes) {
    const L = layer.get(n.id) ?? 0;
    byLayer[L] = byLayer[L] || [];
    byLayer[L].push(n);
  }

  const COL = 280;
  const ROW = 120;
  const nodes: Node<NodeData>[] = [];
  for (const [layerStr, items] of Object.entries(byLayer)) {
    const L = parseInt(layerStr, 10);
    items.sort((a, b) => (a.is_target ? -1 : b.is_target ? 1 : a.name.localeCompare(b.name)));
    const total = items.length;
    items.forEach((n, idx) => {
      const y = (idx - (total - 1) / 2) * ROW;
      nodes.push({
        id: n.id,
        position: { x: L * COL, y },
        data: { ...n, mode: "why-change" },
        type: "lh",
        draggable: true,
      });
    });
  }

  const edges: Edge[] = graph.edges.map((e: ApiEdge) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    type: "smoothstep",
    animated: e.suspect,
    className: e.suspect
      ? "lh-edge-suspect"
      : e.label === "down"
        ? "lh-edge-down"
        : "lh-edge-up",
  }));

  return { nodes, edges };
}

function NodeDetail({
  node,
  onClose,
}: {
  node: ApiNode | null;
  onClose: () => void;
}) {
  if (!node) return null;
  return (
    <div
      className="absolute right-3 top-3 w-[300px] rounded-lg border border-strong bg-elev shadow-xl z-10 p-4"
      role="dialog"
    >
      <div className="flex items-start justify-between mb-2">
        <div>
          <div className="text-[10px] uppercase tracking-wider text-dim">
            {node.entity_type}
          </div>
          <div className="text-sm font-semibold mt-0.5">{node.name}</div>
        </div>
        <button onClick={onClose} className="text-dim hover:text-foreground" aria-label="close">
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="text-[11px] text-muted font-mono break-all">{node.fqn}</div>

      <div className="mt-3 grid gap-2 text-[12px]">
        {node.owner && (
          <div className="flex items-center gap-2">
            <User className="h-3.5 w-3.5 text-dim" />
            <span className="text-muted">Owner:</span>
            <span>{node.owner}</span>
          </div>
        )}
        {node.tier && (
          <div className="flex items-center gap-2">
            <Crown className="h-3.5 w-3.5 text-accent" />
            <span className="text-muted">Tier:</span>
            <span>{node.tier}</span>
          </div>
        )}
        {node.criticality && (
          <div className="flex items-center gap-2">
            {node.criticality === "critical" ? (
              <ShieldAlert className="h-3.5 w-3.5 text-critical" />
            ) : node.criticality === "important" ? (
              <AlertTriangle className="h-3.5 w-3.5 text-important" />
            ) : (
              <CheckCircle2 className="h-3.5 w-3.5 text-normal" />
            )}
            <span className="text-muted">Criticality:</span>
            <span className="capitalize">{node.criticality}</span>
          </div>
        )}
        {node.suspect && (
          <div className="flex items-center gap-2 text-critical">
            <ShieldAlert className="h-3.5 w-3.5" />
            <span>On the suspect cause path</span>
          </div>
        )}
        {node.tags?.length > 0 && (
          <div className="flex items-start gap-2">
            <Tag className="h-3.5 w-3.5 text-dim mt-0.5" />
            <div className="flex flex-wrap gap-1">
              {node.tags.slice(0, 6).map((t) => (
                <span
                  key={t}
                  className="text-[10px] rounded bg-elev-2 border border-default px-1.5 py-0.5 font-mono"
                >
                  {t}
                </span>
              ))}
              {node.tags.length > 6 && (
                <span className="text-[10px] text-dim">+{node.tags.length - 6}</span>
              )}
            </div>
          </div>
        )}
      </div>
      {node.sandbox_url && (
        <a
          href={node.sandbox_url}
          target="_blank"
          rel="noreferrer"
          className="mt-4 inline-flex items-center gap-1.5 text-[12px] text-accent hover:underline"
        >
          <ExternalLink className="h-3.5 w-3.5" />
          Open in OpenMetadata Sandbox
        </a>
      )}
    </div>
  );
}

function GraphInner({ graph }: { graph: ApiGraph }) {
  const { nodes, edges } = useMemo(() => layout(graph), [graph]);
  const [selected, setSelected] = useState<ApiNode | null>(null);
  const rf = useReactFlow();

  // Auto-fit on load and when graph changes
  useEffect(() => {
    const t = setTimeout(() => rf.fitView({ padding: 0.2, duration: 400 }), 100);
    return () => clearTimeout(t);
  }, [graph, rf]);

  const onNodeClick = useCallback(
    (_: React.MouseEvent, node: Node<NodeData>) => {
      setSelected(node.data);
    },
    [],
  );

  return (
    <div className="relative h-full w-full">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodeClick={onNodeClick}
        fitView
        fitViewOptions={{ padding: 0.2 }}
        proOptions={{ hideAttribution: true }}
        nodesDraggable
        edgesFocusable={false}
        defaultEdgeOptions={{ type: "smoothstep" }}
      >
        <Background gap={24} color="#222a36" />
        <MiniMap pannable zoomable nodeColor={(n) => {
          const d = n.data as NodeData;
          if (d.suspect) return "#ef4444";
          if (d.is_target) return "#f4b942";
          if (d.criticality === "critical") return "#ef4444";
          if (d.criticality === "important") return "#f59e0b";
          if (d.criticality === "normal") return "#10b981";
          return "#3a4250";
        }} />
        <Controls showInteractive={false} />
      </ReactFlow>
      <NodeDetail node={selected} onClose={() => setSelected(null)} />
    </div>
  );
}

export function LineageGraphView({ graph }: { graph: ApiGraph }) {
  return (
    <div className="h-full w-full rounded-xl border border-strong bg-elev overflow-hidden">
      <ReactFlowProvider>
        <GraphInner graph={graph} />
      </ReactFlowProvider>
    </div>
  );
}
