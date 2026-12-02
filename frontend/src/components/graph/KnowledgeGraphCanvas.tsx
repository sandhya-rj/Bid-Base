"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Maximize2,
  Minimize2,
  RefreshCw,
  Search,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { GraphEdge, GraphNode, KnowledgeGraph } from "@/lib/types";
import { Badge, Button } from "@/components/ui/Primitives";

export type GraphScopeFilter = "all" | "company" | "opportunity";

interface PositionedNode extends GraphNode {
  x: number;
  y: number;
  radius: number;
  degree: number;
}

const NODE_STYLE: Record<
  string,
  { fill: string; stroke: string; text: string; badgeTone: "blue" | "green" | "orange" | "purple" | "pink" | "neutral" }
> = {
  company: {
    fill: "#1C1917",
    stroke: "#1C1917",
    text: "#FFFFFF",
    badgeTone: "neutral",
  },
  opportunity: {
    fill: "#FFF7ED",
    stroke: "#EA580C",
    text: "#9A3412",
    badgeTone: "orange",
  },
  certification: {
    fill: "#F0FDF4",
    stroke: "#15803D",
    text: "#166534",
    badgeTone: "green",
  },
  capability: {
    fill: "#FAF5FF",
    stroke: "#7E22CE",
    text: "#6B21A8",
    badgeTone: "purple",
  },
  evidence_document: {
    fill: "#EFF6FF",
    stroke: "#1D4ED8",
    text: "#1E40AF",
    badgeTone: "blue",
  },
  naics: {
    fill: "#F4F4F5",
    stroke: "#475569",
    text: "#1E293B",
    badgeTone: "neutral",
  },
  psc: {
    fill: "#F4F4F5",
    stroke: "#64748B",
    text: "#334155",
    badgeTone: "neutral",
  },
  set_aside: {
    fill: "#FFF1F2",
    stroke: "#BE123C",
    text: "#9F1239",
    badgeTone: "pink",
  },
  agency: {
    fill: "#EFF6FF",
    stroke: "#2563EB",
    text: "#1E3A8A",
    badgeTone: "blue",
  },
  amendment: {
    fill: "#FEF2F2",
    stroke: "#B91C1C",
    text: "#991B1B",
    badgeTone: "pink",
  },
  attachment: {
    fill: "#FAF5FF",
    stroke: "#9333EA",
    text: "#581C87",
    badgeTone: "purple",
  },
};

const DEFAULT_NODE_STYLE = {
  fill: "#FFFFFF",
  stroke: "#64748B",
  text: "#1C1917",
  badgeTone: "neutral" as const,
};

function hashAngle(str: string): number {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) % 3600) / 3600 * Math.PI * 2;
}

function computeLayout(
  nodes: GraphNode[],
  edges: GraphEdge[],
  width: number,
  height: number
): Map<string, PositionedNode> {
  const result = new Map<string, PositionedNode>();
  if (nodes.length === 0) return result;

  const degreeMap = new Map<string, number>();
  for (const n of nodes) degreeMap.set(n.id, 0);
  for (const e of edges) {
    degreeMap.set(e.source_node_id, (degreeMap.get(e.source_node_id) || 0) + 1);
    degreeMap.set(e.target_node_id, (degreeMap.get(e.target_node_id) || 0) + 1);
  }

  const cx = width / 2;
  const cy = height / 2;

  // Initialize deterministically by scope + degree so hubs settle cleanly.
  const pos = new Map<string, { x: number; y: number; vx: number; vy: number }>();
  const companyCount = nodes.filter((n) => n.graph_scope === "company").length;
  const oppCount = nodes.filter((n) => n.graph_scope === "opportunity").length;
  const splitScopes = companyCount > 0 && oppCount > 0;

  nodes.forEach((n, idx) => {
    const angle = hashAngle(n.id) + idx * 0.17;
    const isHub = n.node_type === "company" || n.node_type === "opportunity";
    const baseR = isHub ? 80 : 180 + (idx % 5) * 35;
    const anchorX = splitScopes
      ? n.graph_scope === "company"
        ? cx - width * 0.18
        : cx + width * 0.18
      : cx;
    pos.set(n.id, {
      x: anchorX + Math.cos(angle) * baseR,
      y: cy + Math.sin(angle) * baseR,
      vx: 0,
      vy: 0,
    });
  });

  // Fruchterman-Reingold style deterministic force layout
  const nodeIds = nodes.map((n) => n.id);
  const k = Math.max(70, Math.min(140, Math.sqrt((width * height) / Math.max(nodes.length, 1)) * 0.72));
  const iterations = nodes.length > 140 ? 70 : 120;

  for (let iter = 0; iter < iterations; iter++) {
    const temp = Math.max(2, 42 * (1 - iter / iterations));

    // Repulsion
    for (let i = 0; i < nodeIds.length; i++) {
      const idA = nodeIds[i];
      const a = pos.get(idA)!;
      for (let j = i + 1; j < nodeIds.length; j++) {
        const idB = nodeIds[j];
        const b = pos.get(idB)!;
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let distSq = dx * dx + dy * dy;
        if (distSq < 1) {
          dx = 1;
          dy = 1;
          distSq = 2;
        }
        const dist = Math.sqrt(distSq);
        if (dist > k * 4) continue;
        const force = (k * k) / dist;
        const fx = (dx / dist) * force * 0.35;
        const fy = (dy / dist) * force * 0.35;
        a.vx += fx;
        a.vy += fy;
        b.vx -= fx;
        b.vy -= fy;
      }
    }

    // Attraction along edges
    for (const e of edges) {
      const a = pos.get(e.source_node_id);
      const b = pos.get(e.target_node_id);
      if (!a || !b) continue;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.max(1, Math.sqrt(dx * dx + dy * dy));
      const ideal = k * 0.95;
      const force = ((dist - ideal) / k) * 14;
      const fx = (dx / dist) * force;
      const fy = (dy / dist) * force;
      a.vx += fx;
      a.vy += fy;
      b.vx -= fx;
      b.vy -= fy;
    }

    // Gentle centering gravity
    for (const n of nodes) {
      const p = pos.get(n.id)!;
      const targetX = splitScopes
        ? n.graph_scope === "company"
          ? cx - width * 0.16
          : cx + width * 0.16
        : cx;
      p.vx += (targetX - p.x) * 0.035;
      p.vy += (cy - p.y) * 0.035;

      const speed = Math.sqrt(p.vx * p.vx + p.vy * p.vy);
      if (speed > 0) {
        const step = Math.min(speed, temp);
        p.x += (p.vx / speed) * step;
        p.y += (p.vy / speed) * step;
      }
      p.vx = 0;
      p.vy = 0;
    }
  }

  for (const n of nodes) {
    const p = pos.get(n.id)!;
    const deg = degreeMap.get(n.id) || 0;
    const isMain = n.node_type === "company" || n.node_type === "opportunity";
    const radius = isMain ? 22 : Math.min(19, 11 + Math.sqrt(deg) * 2.4);
    result.set(n.id, {
      ...n,
      x: p.x,
      y: p.y,
      radius,
      degree: deg,
    });
  }

  return result;
}

export function KnowledgeGraphCanvas({
  companyGraph,
  opportunityGraph,
  loading = false,
  onRefresh,
  initialScope = "all",
  heightClass = "h-[calc(100vh-116px)]",
}: {
  companyGraph: KnowledgeGraph | null;
  opportunityGraph: KnowledgeGraph | null;
  loading?: boolean;
  onRefresh?: () => void;
  initialScope?: GraphScopeFilter;
  heightClass?: string;
}) {
  const [scope, setScope] = useState<GraphScopeFilter>(initialScope);
  const [searchQuery, setSearchQuery] = useState("");
  const [hiddenTypes, setHiddenTypes] = useState<Set<string>>(new Set());
  const [showEdgeLabels, setShowEdgeLabels] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);

  // Pan & Zoom state
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [manualPositions, setManualPositions] = useState<
    Record<string, { x: number; y: number }>
  >({});

  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragState = useRef<
    | { mode: "pan"; startX: number; startY: number; origPanX: number; origPanY: number }
    | { mode: "node"; nodeId: string; startX: number; startY: number; origX: number; origY: number }
    | null
  >(null);

  const VIEWBOX_W = 1200;
  const VIEWBOX_H = 760;

  // Merge graphs by scope
  const merged = useMemo(() => {
    const nodeMap = new Map<string, GraphNode>();
    const edgeMap = new Map<string, GraphEdge>();

    const sources: KnowledgeGraph[] = [];
    if ((scope === "all" || scope === "company") && companyGraph) {
      sources.push(companyGraph);
    }
    if ((scope === "all" || scope === "opportunity") && opportunityGraph) {
      sources.push(opportunityGraph);
    }

    for (const g of sources) {
      for (const n of g.nodes) nodeMap.set(n.id, n);
      for (const e of g.edges) edgeMap.set(e.id, e);
    }

    return {
      nodes: Array.from(nodeMap.values()),
      edges: Array.from(edgeMap.values()),
    };
  }, [companyGraph, opportunityGraph, scope]);

  // All available node types in current scope
  const nodeTypes = useMemo(() => {
    const counts = new Map<string, number>();
    for (const n of merged.nodes) {
      counts.set(n.node_type, (counts.get(n.node_type) || 0) + 1);
    }
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
  }, [merged.nodes]);

  // Filtered nodes & edges
  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const visibleNodes = merged.nodes.filter((n) => {
      if (hiddenTypes.has(n.node_type)) return false;
      if (!q) return true;
      return (
        n.label.toLowerCase().includes(q) ||
        n.node_type.toLowerCase().includes(q) ||
        n.external_key.toLowerCase().includes(q)
      );
    });
    const visibleIds = new Set(visibleNodes.map((n) => n.id));
    const visibleEdges = merged.edges.filter(
      (e) => visibleIds.has(e.source_node_id) && visibleIds.has(e.target_node_id)
    );
    return { nodes: visibleNodes, edges: visibleEdges };
  }, [merged, hiddenTypes, searchQuery]);

  // Compute deterministic layout
  const baseLayout = useMemo(
    () => computeLayout(filtered.nodes, filtered.edges, VIEWBOX_W, VIEWBOX_H),
    [filtered.nodes, filtered.edges]
  );

  // Reset manual drags when scope changes
  useEffect(() => {
    setManualPositions({});
    setSelectedNodeId(null);
    setPan({ x: 0, y: 0 });
    setZoom(1);
  }, [scope]);

  const positionedNodes = useMemo(() => {
    const map = new Map<string, PositionedNode>();
    baseLayout.forEach((node, id) => {
      const override = manualPositions[id];
      map.set(
        id,
        override ? { ...node, x: override.x, y: override.y } : node
      );
    });
    return map;
  }, [baseLayout, manualPositions]);

  const activeFocusId = hoveredNodeId || selectedNodeId;
  const connectedIds = useMemo(() => {
    if (!activeFocusId) return null;
    const set = new Set<string>([activeFocusId]);
    for (const e of filtered.edges) {
      if (e.source_node_id === activeFocusId) set.add(e.target_node_id);
      if (e.target_node_id === activeFocusId) set.add(e.source_node_id);
    }
    return set;
  }, [activeFocusId, filtered.edges]);

  const selectedNode = selectedNodeId
    ? positionedNodes.get(selectedNodeId) || null
    : null;

  const selectedNeighbors = useMemo(() => {
    if (!selectedNodeId) return { outgoing: [] as Array<{ edge: GraphEdge; node: PositionedNode }>, incoming: [] as Array<{ edge: GraphEdge; node: PositionedNode }> };
    const outgoing: Array<{ edge: GraphEdge; node: PositionedNode }> = [];
    const incoming: Array<{ edge: GraphEdge; node: PositionedNode }> = [];
    for (const e of filtered.edges) {
      if (e.source_node_id === selectedNodeId) {
        const target = positionedNodes.get(e.target_node_id);
        if (target) outgoing.push({ edge: e, node: target });
      }
      if (e.target_node_id === selectedNodeId) {
        const source = positionedNodes.get(e.source_node_id);
        if (source) incoming.push({ edge: e, node: source });
      }
    }
    return { outgoing, incoming };
  }, [selectedNodeId, filtered.edges, positionedNodes]);

  const toggleType = (t: string) => {
    setHiddenTypes((prev) => {
      const next = new Set(prev);
      if (next.has(t)) next.delete(t);
      else next.add(t);
      return next;
    });
  };

  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setManualPositions({});
  };

  const handleWheel = (e: React.WheelEvent<SVGSVGElement>) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    setZoom((z) => Math.min(4, Math.max(0.35, Number((z * factor).toFixed(2)))));
  };

  const handleSvgMouseDown = (e: React.MouseEvent<SVGSVGElement>) => {
    if (e.target === svgRef.current || (e.target as HTMLElement).dataset?.bg === "true") {
      dragState.current = {
        mode: "pan",
        startX: e.clientX,
        startY: e.clientY,
        origPanX: pan.x,
        origPanY: pan.y,
      };
    }
  };

  const handleSvgMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const ds = dragState.current;
    if (!ds || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const scaleX = VIEWBOX_W / Math.max(rect.width, 1) / zoom;
    const scaleY = VIEWBOX_H / Math.max(rect.height, 1) / zoom;

    if (ds.mode === "pan") {
      setPan({
        x: ds.origPanX + (e.clientX - ds.startX) * scaleX,
        y: ds.origPanY + (e.clientY - ds.startY) * scaleY,
      });
    } else if (ds.mode === "node") {
      const nx = ds.origX + (e.clientX - ds.startX) * scaleX;
      const ny = ds.origY + (e.clientY - ds.startY) * scaleY;
      setManualPositions((prev) => ({
        ...prev,
        [ds.nodeId]: { x: nx, y: ny },
      }));
    }
  };

  const handleSvgMouseUp = () => {
    dragState.current = null;
  };

  const vbW = VIEWBOX_W / zoom;
  const vbH = VIEWBOX_H / zoom;
  const vbX = (VIEWBOX_W - vbW) / 2 - pan.x;
  const vbY = (VIEWBOX_H - vbH) / 2 - pan.y;

  return (
    <div className={`flex flex-col bg-canvas border border-border-default rounded-card overflow-hidden ${heightClass}`}>
      {/* Controls Bar */}
      <div className="border-b border-border-default bg-surface px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {/* Scope Selector */}
          <div className="inline-flex rounded-btn border border-border-default bg-surface-subtle p-0.5">
            {(
              [
                { id: "all", label: "All Scopes" },
                { id: "company", label: "Company" },
                { id: "opportunity", label: "Opportunities" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setScope(opt.id)}
                className={`px-2.5 py-1 text-[11px] font-bold uppercase tracking-[0.06em] rounded-btn transition-colors ${
                  scope === opt.id
                    ? "bg-action-primary text-white"
                    : "text-ink-secondary hover:text-ink-primary"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {/* Search */}
          <div className="relative">
            <Search className="h-3.5 w-3.5 text-ink-muted absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter nodes..."
              className="pl-8 pr-3 py-1.5 text-xs rounded-btn border border-border-default bg-surface text-ink-primary w-48 focus:outline-none focus:border-ink-primary"
            />
          </div>

          <Badge tone="blue">
            {filtered.nodes.length} Nodes · {filtered.edges.length} Edges
          </Badge>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowEdgeLabels((v) => !v)}
            className={`px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.08em] rounded-btn border transition-colors ${
              showEdgeLabels
                ? "border-ink-primary bg-action-primary text-white"
                : "border-border-default bg-surface text-ink-secondary hover:border-ink-primary"
            }`}
          >
            {showEdgeLabels ? "Edge Labels: On" : "Edge Labels: Off"}
          </button>

          <div className="inline-flex items-center rounded-btn border border-border-default bg-surface">
            <button
              type="button"
              title="Zoom out"
              onClick={() => setZoom((z) => Math.max(0.35, Number((z * 0.85).toFixed(2))))}
              className="p-1.5 text-ink-secondary hover:text-ink-primary border-r border-border-default"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="px-2 text-[11px] font-mono text-ink-secondary min-w-[46px] text-center">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              title="Zoom in"
              onClick={() => setZoom((z) => Math.min(4, Number((z * 1.15).toFixed(2))))}
              className="p-1.5 text-ink-secondary hover:text-ink-primary border-l border-border-default"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
          </div>

          <Button variant="outline" onClick={resetView} className="px-2.5 py-1.5">
            {zoom === 1 && pan.x === 0 && pan.y === 0 ? (
              <Maximize2 className="h-3.5 w-3.5" />
            ) : (
              <Minimize2 className="h-3.5 w-3.5" />
            )}
            Reset
          </Button>

          {onRefresh ? (
            <Button
              variant="outline"
              onClick={onRefresh}
              disabled={loading}
              className="px-2.5 py-1.5"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
          ) : null}
        </div>
      </div>

      {/* Node Type Filter Legend */}
      <div className="border-b border-border-subtle bg-sidebar px-4 py-2 flex flex-wrap items-center gap-1.5">
        <span className="bb-label-uppercase text-ink-muted mr-1">Node Types:</span>
        {nodeTypes.map(([type, count]) => {
          const style = NODE_STYLE[type] || DEFAULT_NODE_STYLE;
          const hidden = hiddenTypes.has(type);
          return (
            <button
              key={type}
              type="button"
              onClick={() => toggleType(type)}
              className={`inline-flex items-center gap-1.5 rounded-badge border px-2 py-0.5 text-[10px] font-bold uppercase tracking-[0.06em] transition-opacity ${
                hidden ? "opacity-40 bg-surface border-border-default text-ink-muted" : "bg-surface border-border-default text-ink-primary hover:border-ink-primary"
              }`}
            >
              <span
                className="h-2.5 w-2.5 rounded-full inline-block border"
                style={{ backgroundColor: style.fill, borderColor: style.stroke }}
              />
              {type.replaceAll("_", " ")} ({count})
            </button>
          );
        })}
      </div>

      {/* Main Graph Viewport + Optional Inspector */}
      <div className="flex-1 min-h-0 flex relative bg-dot-grid">
        {filtered.nodes.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
            <div className="text-sm font-semibold text-ink-primary">
              {loading ? "Loading Knowledge Graph..." : "No graph nodes match the current filter."}
            </div>
            <p className="mt-1 text-xs text-ink-muted max-w-md">
              Sync SAM.gov opportunities or save your Company Profile to populate NetworkX graph entities and relationships.
            </p>
          </div>
        ) : (
          <svg
            ref={svgRef}
            viewBox={`${vbX} ${vbY} ${vbW} ${vbH}`}
            onWheel={handleWheel}
            onMouseDown={handleSvgMouseDown}
            onMouseMove={handleSvgMouseMove}
            onMouseUp={handleSvgMouseUp}
            onMouseLeave={handleSvgMouseUp}
            className="flex-1 w-full h-full cursor-grab active:cursor-grabbing select-none"
          >
            <defs>
              <marker
                id="bb-arrow"
                viewBox="0 0 10 10"
                refX="18"
                refY="5"
                markerWidth="5"
                markerHeight="5"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#94A3B8" />
              </marker>
              <marker
                id="bb-arrow-active"
                viewBox="0 0 10 10"
                refX="18"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#EA580C" />
              </marker>
            </defs>

            <rect
              data-bg="true"
              x={vbX - 2000}
              y={vbY - 2000}
              width={vbW + 4000}
              height={vbH + 4000}
              fill="transparent"
              onClick={() => setSelectedNodeId(null)}
            />

            {/* Edges */}
            <g>
              {filtered.edges.map((e) => {
                const src = positionedNodes.get(e.source_node_id);
                const tgt = positionedNodes.get(e.target_node_id);
                if (!src || !tgt) return null;
                const isHighlighted =
                  activeFocusId &&
                  (e.source_node_id === activeFocusId ||
                    e.target_node_id === activeFocusId);
                const dimmed = activeFocusId && !isHighlighted;
                const mx = (src.x + tgt.x) / 2;
                const my = (src.y + tgt.y) / 2;
                return (
                  <g key={e.id} opacity={dimmed ? 0.14 : isHighlighted ? 1 : 0.55}>
                    <line
                      x1={src.x}
                      y1={src.y}
                      x2={tgt.x}
                      y2={tgt.y}
                      stroke={isHighlighted ? "#EA580C" : "#94A3B8"}
                      strokeWidth={isHighlighted ? 2 : 1.15}
                      markerEnd={
                        isHighlighted ? "url(#bb-arrow-active)" : "url(#bb-arrow)"
                      }
                    />
                    {(showEdgeLabels || isHighlighted) && (
                      <text
                        x={mx}
                        y={my - 4}
                        textAnchor="middle"
                        fontSize={8.5}
                        fontWeight={700}
                        fill={isHighlighted ? "#C2410C" : "#64748B"}
                        className="pointer-events-none"
                      >
                        {e.edge_type}
                      </text>
                    )}
                  </g>
                );
              })}
            </g>

            {/* Nodes */}
            <g>
              {Array.from(positionedNodes.values()).map((n) => {
                const style = NODE_STYLE[n.node_type] || DEFAULT_NODE_STYLE;
                const isSelected = selectedNodeId === n.id;
                const isConnected = !connectedIds || connectedIds.has(n.id);
                const shortLabel =
                  n.label.length > 26 ? `${n.label.slice(0, 24)}…` : n.label;

                return (
                  <g
                    key={n.id}
                    transform={`translate(${n.x}, ${n.y})`}
                    opacity={isConnected ? 1 : 0.2}
                    className="cursor-pointer"
                    onMouseEnter={() => setHoveredNodeId(n.id)}
                    onMouseLeave={() => setHoveredNodeId(null)}
                    onMouseDown={(ev) => {
                      ev.stopPropagation();
                      dragState.current = {
                        mode: "node",
                        nodeId: n.id,
                        startX: ev.clientX,
                        startY: ev.clientY,
                        origX: n.x,
                        origY: n.y,
                      };
                    }}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      setSelectedNodeId(n.id);
                    }}
                  >
                    {isSelected && (
                      <circle
                        r={n.radius + 5}
                        fill="none"
                        stroke="#EA580C"
                        strokeWidth={2}
                        strokeDasharray="3 2"
                      />
                    )}
                    <circle
                      r={n.radius}
                      fill={style.fill}
                      stroke={style.stroke}
                      strokeWidth={isSelected ? 2.5 : 1.75}
                    />
                    <text
                      textAnchor="middle"
                      dy="0.35em"
                      fontSize={n.radius > 17 ? 9 : 8}
                      fontWeight={700}
                      fill={style.text}
                      className="pointer-events-none uppercase"
                    >
                      {n.node_type.slice(0, 3)}
                    </text>
                    <g transform={`translate(0, ${n.radius + 12})`}>
                      <text
                        textAnchor="middle"
                        fontSize={10}
                        fontWeight={isSelected ? 700 : 500}
                        fill="#1C1917"
                        stroke="#FAF9F6"
                        strokeWidth={3}
                        paintOrder="stroke"
                        className="pointer-events-none"
                      >
                        {shortLabel}
                      </text>
                    </g>
                  </g>
                );
              })}
            </g>
          </svg>
        )}

        {/* Selected Node Details Drawer */}
        {selectedNode ? (
          <aside className="w-[340px] shrink-0 border-l border-border-default bg-surface p-4 overflow-y-auto space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-1.5">
                  <Badge
                    tone={
                      (NODE_STYLE[selectedNode.node_type] || DEFAULT_NODE_STYLE)
                        .badgeTone
                    }
                  >
                    {selectedNode.node_type}
                  </Badge>
                  <Badge tone="neutral">{selectedNode.graph_scope}</Badge>
                </div>
                <h3 className="mt-2 text-sm font-bold text-ink-primary leading-snug">
                  {selectedNode.label}
                </h3>
                <div className="mt-0.5 text-[11px] font-mono text-ink-muted break-all">
                  {selectedNode.external_key}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedNodeId(null)}
                className="text-xs text-ink-muted hover:text-ink-primary px-1.5 py-0.5 border border-border-default rounded-btn"
              >
                Close
              </button>
            </div>

            {Object.keys(selectedNode.properties || {}).length > 0 && (
              <div>
                <div className="bb-label-uppercase text-ink-muted mb-1.5">
                  Properties
                </div>
                <div className="rounded-btn border border-border-subtle bg-canvas p-2.5 space-y-1.5 text-xs">
                  {Object.entries(selectedNode.properties).map(([k, v]) => (
                    <div key={k} className="flex justify-between gap-2">
                      <span className="text-ink-muted font-mono">{k}</span>
                      <span className="text-ink-primary font-medium text-right break-all">
                        {v === null || v === undefined ? "—" : String(v)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div>
              <div className="bb-label-uppercase text-ink-muted mb-1.5">
                Outgoing Edges ({selectedNeighbors.outgoing.length})
              </div>
              {selectedNeighbors.outgoing.length === 0 ? (
                <p className="text-xs text-ink-muted">None</p>
              ) : (
                <div className="space-y-1.5">
                  {selectedNeighbors.outgoing.map(({ edge, node }) => (
                    <button
                      key={edge.id}
                      type="button"
                      onClick={() => setSelectedNodeId(node.id)}
                      className="w-full text-left rounded-btn border border-border-subtle bg-canvas hover:border-ink-primary p-2 text-xs transition-colors"
                    >
                      <div className="text-[10px] font-bold uppercase tracking-[0.06em] text-accent-orange">
                        {edge.edge_type} →
                      </div>
                      <div className="font-medium text-ink-primary truncate mt-0.5">
                        {node.label}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div>
              <div className="bb-label-uppercase text-ink-muted mb-1.5">
                Incoming Edges ({selectedNeighbors.incoming.length})
              </div>
              {selectedNeighbors.incoming.length === 0 ? (
                <p className="text-xs text-ink-muted">None</p>
              ) : (
                <div className="space-y-1.5">
                  {selectedNeighbors.incoming.map(({ edge, node }) => (
                    <button
                      key={edge.id}
                      type="button"
                      onClick={() => setSelectedNodeId(node.id)}
                      className="w-full text-left rounded-btn border border-border-subtle bg-canvas hover:border-ink-primary p-2 text-xs transition-colors"
                    >
                      <div className="text-[10px] font-bold uppercase tracking-[0.06em] text-ink-secondary">
                        ← {edge.edge_type}
                      </div>
                      <div className="font-medium text-ink-primary truncate mt-0.5">
                        {node.label}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </aside>
        ) : null}
      </div>
    </div>
  );
}
