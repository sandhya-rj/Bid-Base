"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Maximize2,
  Minimize2,
  RefreshCw,
  Search,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type {
  CanonicalGraphEdge,
  CanonicalGraphNode,
  CanonicalGraphPayload,
} from "@/lib/types";
import { Badge, Button } from "@/components/ui/Primitives";

export type GraphScopeFilter = "all" | "company" | "opportunity" | "conflicts";

interface PositionedNode extends CanonicalGraphNode {
  x: number;
  y: number;
  radius: number;
  degree: number;
}

const NODE_STYLE: Record<
  string,
  { fill: string; stroke: string; text: string; badgeTone: "blue" | "green" | "orange" | "purple" | "pink" | "neutral" }
> = {
  LegalEntity: { fill: "#1C1917", stroke: "#1C1917", text: "#FFFFFF", badgeTone: "neutral" },
  company: { fill: "#1C1917", stroke: "#1C1917", text: "#FFFFFF", badgeTone: "neutral" },
  Opportunity: { fill: "#FFF7ED", stroke: "#EA580C", text: "#9A3412", badgeTone: "orange" },
  opportunity: { fill: "#FFF7ED", stroke: "#EA580C", text: "#9A3412", badgeTone: "orange" },
  Certification: { fill: "#F0FDF4", stroke: "#15803D", text: "#166534", badgeTone: "green" },
  certification: { fill: "#F0FDF4", stroke: "#15803D", text: "#166534", badgeTone: "green" },
  Capability: { fill: "#FAF5FF", stroke: "#7E22CE", text: "#6B21A8", badgeTone: "purple" },
  capability: { fill: "#FAF5FF", stroke: "#7E22CE", text: "#6B21A8", badgeTone: "purple" },
  EvidenceDocument: { fill: "#EFF6FF", stroke: "#1D4ED8", text: "#1E40AF", badgeTone: "blue" },
  evidence_document: { fill: "#EFF6FF", stroke: "#1D4ED8", text: "#1E40AF", badgeTone: "blue" },
  Agency: { fill: "#EFF6FF", stroke: "#1D4ED8", text: "#1E3A8A", badgeTone: "blue" },
  agency: { fill: "#EFF6FF", stroke: "#1D4ED8", text: "#1E3A8A", badgeTone: "blue" },
  Contract: { fill: "#F0FDF4", stroke: "#15803D", text: "#14532D", badgeTone: "green" },
  FinancialRecord: { fill: "#FFF7ED", stroke: "#C2410C", text: "#9A3412", badgeTone: "orange" },
  Registration: { fill: "#F4F4F5", stroke: "#1C1917", text: "#1C1917", badgeTone: "neutral" },
  Classification: { fill: "#F4F4F5", stroke: "#475569", text: "#1E293B", badgeTone: "neutral" },
  naics: { fill: "#F4F4F5", stroke: "#475569", text: "#1E293B", badgeTone: "neutral" },
  set_aside: { fill: "#FFF1F2", stroke: "#BE123C", text: "#9F1239", badgeTone: "pink" },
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
  return (((h >>> 0) % 3600) / 3600) * Math.PI * 2;
}

function computeLayout(
  nodes: CanonicalGraphNode[],
  edges: CanonicalGraphEdge[],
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
  const pos = new Map<string, { x: number; y: number; vx: number; vy: number }>();
  const hasComp = nodes.some((n) => n.graph_scope === "company");
  const hasOpp = nodes.some((n) => n.graph_scope === "opportunity");
  const split = hasComp && hasOpp;

  nodes.forEach((n, idx) => {
    const angle = hashAngle(n.id) + idx * 0.17;
    const isHub = ["company", "LegalEntity", "opportunity", "Opportunity"].includes(n.node_type);
    const baseR = isHub ? 80 : 185 + (idx % 5) * 32;
    const anchorX = split ? (n.graph_scope === "company" ? cx - width * 0.16 : cx + width * 0.16) : cx;
    pos.set(n.id, { x: anchorX + Math.cos(angle) * baseR, y: cy + Math.sin(angle) * baseR, vx: 0, vy: 0 });
  });

  const nodeIds = nodes.map((n) => n.id);
  const k = Math.max(70, Math.min(140, Math.sqrt((width * height) / Math.max(nodes.length, 1)) * 0.72));
  const iterations = nodes.length > 140 ? 65 : 110;

  for (let iter = 0; iter < iterations; iter++) {
    const temp = Math.max(2, 42 * (1 - iter / iterations));
    for (let i = 0; i < nodeIds.length; i++) {
      const a = pos.get(nodeIds[i])!;
      for (let j = i + 1; j < nodeIds.length; j++) {
        const b = pos.get(nodeIds[j])!;
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let d2 = dx * dx + dy * dy;
        if (d2 < 1) {
          dx = 1;
          dy = 1;
          d2 = 2;
        }
        const d = Math.sqrt(d2);
        if (d > k * 4) continue;
        const f = ((k * k) / d) * 0.35;
        a.vx += (dx / d) * f;
        a.vy += (dy / d) * f;
        b.vx -= (dx / d) * f;
        b.vy -= (dy / d) * f;
      }
    }
    for (const e of edges) {
      const a = pos.get(e.source_node_id);
      const b = pos.get(e.target_node_id);
      if (!a || !b) continue;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const d = Math.max(1, Math.sqrt(dx * dx + dy * dy));
      const f = ((d - k * 0.95) / k) * 14;
      a.vx += (dx / d) * f;
      a.vy += (dy / d) * f;
      b.vx -= (dx / d) * f;
      b.vy -= (dy / d) * f;
    }
    for (const n of nodes) {
      const p = pos.get(n.id)!;
      const tx = split ? (n.graph_scope === "company" ? cx - width * 0.14 : cx + width * 0.14) : cx;
      p.vx += (tx - p.x) * 0.035;
      p.vy += (cy - p.y) * 0.035;
      const sp = Math.sqrt(p.vx * p.vx + p.vy * p.vy);
      if (sp > 0) {
        const step = Math.min(sp, temp);
        p.x += (p.vx / sp) * step;
        p.y += (p.vy / sp) * step;
      }
      p.vx = 0;
      p.vy = 0;
    }
  }

  for (const n of nodes) {
    const p = pos.get(n.id)!;
    const deg = degreeMap.get(n.id) || 0;
    const isMain = ["company", "LegalEntity", "opportunity", "Opportunity"].includes(n.node_type);
    result.set(n.id, {
      ...n,
      x: p.x,
      y: p.y,
      radius: isMain ? 22 : Math.min(19, 11 + Math.sqrt(deg) * 2.3),
      degree: deg,
    });
  }
  return result;
}

export function KnowledgeGraphCanvas({
  graph,
  scope,
  onScopeChange,
  includeSuperseded,
  onToggleSuperseded,
  asOfDate,
  onAsOfDateChange,
  loading = false,
  onRefresh,
  onVerifyNode,
  onUpdateNodeLabel,
  heightClass = "flex-1 min-h-0",
}: {
  graph: CanonicalGraphPayload | null;
  scope: GraphScopeFilter;
  onScopeChange: (s: GraphScopeFilter) => void;
  includeSuperseded: boolean;
  onToggleSuperseded: () => void;
  asOfDate: string;
  onAsOfDateChange: (d: string) => void;
  loading?: boolean;
  onRefresh?: () => void;
  onVerifyNode?: (nodeId: string) => Promise<void>;
  onUpdateNodeLabel?: (nodeId: string, label: string) => Promise<void>;
  heightClass?: string;
}) {
  const [searchQuery, setSearchQuery] = useState("");
  const [hiddenTypes, setHiddenTypes] = useState<Set<string>>(new Set());
  const [showEdgeLabels, setShowEdgeLabels] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);
  const [editLabel, setEditLabel] = useState("");
  const [editingLabel, setEditingLabel] = useState(false);

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [manualPositions, setManualPositions] = useState<Record<string, { x: number; y: number }>>({});

  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragState = useRef<
    | { mode: "pan"; startX: number; startY: number; origPanX: number; origPanY: number }
    | { mode: "node"; nodeId: string; startX: number; startY: number; origX: number; origY: number }
    | null
  >(null);

  const VIEWBOX_W = 1200;
  const VIEWBOX_H = 760;

  const nodeTypes = useMemo(() => {
    const counts = new Map<string, number>();
    for (const n of graph?.nodes || []) {
      counts.set(n.node_type, (counts.get(n.node_type) || 0) + 1);
    }
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
  }, [graph]);

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const visibleNodes = (graph?.nodes || []).filter((n) => {
      if (hiddenTypes.has(n.node_type)) return false;
      if (!q) return true;
      return (
        n.label.toLowerCase().includes(q) ||
        n.node_type.toLowerCase().includes(q) ||
        n.external_key.toLowerCase().includes(q) ||
        (n.aliases || []).some((a) => a.toLowerCase().includes(q))
      );
    });
    const visibleIds = new Set(visibleNodes.map((n) => n.id));
    const visibleEdges = (graph?.edges || []).filter(
      (e) => visibleIds.has(e.source_node_id) && visibleIds.has(e.target_node_id)
    );
    return { nodes: visibleNodes, edges: visibleEdges };
  }, [graph, hiddenTypes, searchQuery]);

  const baseLayout = useMemo(
    () => computeLayout(filtered.nodes, filtered.edges, VIEWBOX_W, VIEWBOX_H),
    [filtered.nodes, filtered.edges]
  );

  useEffect(() => {
    setManualPositions({});
    setSelectedNodeId(null);
    setPan({ x: 0, y: 0 });
    setZoom(1);
  }, [scope]);

  const positionedNodes = useMemo(() => {
    const map = new Map<string, PositionedNode>();
    baseLayout.forEach((node, id) => {
      const ov = manualPositions[id];
      map.set(id, ov ? { ...node, x: ov.x, y: ov.y } : node);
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

  const selectedNode = selectedNodeId ? positionedNodes.get(selectedNodeId) || null : null;

  const selectedNeighbors = useMemo(() => {
    if (!selectedNodeId) return { outgoing: [] as Array<{ edge: CanonicalGraphEdge; node: PositionedNode }>, incoming: [] as Array<{ edge: CanonicalGraphEdge; node: PositionedNode }> };
    const outgoing: Array<{ edge: CanonicalGraphEdge; node: PositionedNode }> = [];
    const incoming: Array<{ edge: CanonicalGraphEdge; node: PositionedNode }> = [];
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
      dragState.current = { mode: "pan", startX: e.clientX, startY: e.clientY, origPanX: pan.x, origPanY: pan.y };
    }
  };

  const handleSvgMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const ds = dragState.current;
    if (!ds || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const scaleX = VIEWBOX_W / Math.max(rect.width, 1) / zoom;
    const scaleY = VIEWBOX_H / Math.max(rect.height, 1) / zoom;
    if (ds.mode === "pan") {
      setPan({ x: ds.origPanX + (e.clientX - ds.startX) * scaleX, y: ds.origPanY + (e.clientY - ds.startY) * scaleY });
    } else if (ds.mode === "node") {
      setManualPositions((prev) => ({
        ...prev,
        [ds.nodeId]: { x: ds.origX + (e.clientX - ds.startX) * scaleX, y: ds.origY + (e.clientY - ds.startY) * scaleY },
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

  const edgeColor = (e: CanonicalGraphEdge, highlighted: boolean) => {
    if (e.edge_type === "CONFLICTS_WITH") return "#DC2626";
    if (e.edge_type === "SUPERSEDES") return "#7E22CE";
    if (e.edge_type.startsWith("SATISFIED_BY_") || e.edge_type === "PROVEN_BY_PAST_PERFORMANCE") {
      return highlighted ? "#15803D" : "#16A34A";
    }
    return highlighted ? "#EA580C" : "#94A3B8";
  };

  return (
    <div className={`flex flex-col bg-canvas border border-border-default rounded-card overflow-hidden ${heightClass}`}>
      {/* Controls Bar */}
      <div className="border-b border-border-default bg-surface px-4 py-2.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-btn border border-border-default bg-surface-subtle p-0.5">
            {(
              [
                { id: "all", label: "Unified" },
                { id: "company", label: "Company" },
                { id: "opportunity", label: "Opportunities" },
                { id: "conflicts", label: "Conflicts & Temporal" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                data-testid={`graph-scope-${opt.id}`}
                onClick={() => onScopeChange(opt.id)}
                className={`px-2.5 py-1 text-[11px] font-bold uppercase tracking-[0.06em] rounded-btn transition-colors ${
                  scope === opt.id ? "bg-action-primary text-white" : "text-ink-secondary hover:text-ink-primary"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="relative">
            <Search className="h-3.5 w-3.5 text-ink-muted absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter nodes or aliases..."
              className="pl-8 pr-3 py-1.5 text-xs rounded-btn border border-border-default bg-surface text-ink-primary w-44 focus:outline-none"
            />
          </div>

          <input
            type="date"
            title="Bi-temporal As-of Date"
            value={asOfDate}
            onChange={(e) => onAsOfDateChange(e.target.value)}
            className="rounded-btn border border-border-default bg-surface px-2 py-1 text-xs"
          />

          <button
            type="button"
            onClick={onToggleSuperseded}
            className={`px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.06em] rounded-btn border ${
              includeSuperseded ? "border-ink-primary bg-action-primary text-white" : "border-border-default bg-surface text-ink-secondary"
            }`}
          >
            {includeSuperseded ? "Superseded: Shown" : "Active Only"}
          </button>

          <Badge tone="blue">{filtered.nodes.length} Nodes · {filtered.edges.length} Edges</Badge>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowEdgeLabels((v) => !v)}
            className={`px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.08em] rounded-btn border ${
              showEdgeLabels ? "border-ink-primary bg-action-primary text-white" : "border-border-default bg-surface text-ink-secondary"
            }`}
          >
            {showEdgeLabels ? "Edge Labels: On" : "Edge Labels: Off"}
          </button>

          <div className="inline-flex items-center rounded-btn border border-border-default bg-surface">
            <button type="button" title="Zoom out" onClick={() => setZoom((z) => Math.max(0.35, Number((z * 0.85).toFixed(2))))} className="p-1.5 text-ink-secondary border-r border-border-default"><ZoomOut className="h-3.5 w-3.5" /></button>
            <span className="px-2 text-[11px] font-mono text-ink-secondary min-w-[44px] text-center">{Math.round(zoom * 100)}%</span>
            <button type="button" title="Zoom in" onClick={() => setZoom((z) => Math.min(4, Number((z * 1.15).toFixed(2))))} className="p-1.5 text-ink-secondary border-l border-border-default"><ZoomIn className="h-3.5 w-3.5" /></button>
          </div>

          <Button variant="outline" onClick={resetView} className="px-2.5 py-1.5">
            {zoom === 1 && pan.x === 0 && pan.y === 0 ? <Maximize2 className="h-3.5 w-3.5" /> : <Minimize2 className="h-3.5 w-3.5" />}
            Reset
          </Button>
          {onRefresh ? (
            <Button variant="outline" onClick={onRefresh} disabled={loading} className="px-2.5 py-1.5">
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
          ) : null}
        </div>
      </div>

      {/* Node Type Legend */}
      <div className="border-b border-border-subtle bg-sidebar px-4 py-1.5 flex flex-wrap items-center gap-1.5">
        <span className="bb-label-uppercase text-ink-muted mr-1">Entities:</span>
        {nodeTypes.map(([type, count]) => {
          const style = NODE_STYLE[type] || DEFAULT_NODE_STYLE;
          const hidden = hiddenTypes.has(type);
          return (
            <button
              key={type}
              type="button"
              onClick={() => toggleType(type)}
              className={`inline-flex items-center gap-1.5 rounded-badge border px-2 py-0.5 text-[10px] font-bold uppercase tracking-[0.06em] ${
                hidden ? "opacity-40 bg-surface border-border-default text-ink-muted" : "bg-surface border-border-default text-ink-primary"
              }`}
            >
              <span className="h-2.5 w-2.5 rounded-full inline-block border" style={{ backgroundColor: style.fill, borderColor: style.stroke }} />
              {type.replaceAll("_", " ")} ({count})
            </button>
          );
        })}
      </div>

      {/* Graph Canvas + Provenance & Temporal Inspector Drawer */}
      <div className="flex-1 min-h-0 flex relative bg-dot-grid">
        {filtered.nodes.length === 0 ? (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
            <div className="text-sm font-semibold text-ink-primary">
              {loading ? "Loading Canonical Knowledge Graph..." : "No graph nodes match the current filter."}
            </div>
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
            <rect
              data-bg="true"
              x={vbX - 2000}
              y={vbY - 2000}
              width={vbW + 4000}
              height={vbH + 4000}
              fill="transparent"
              onClick={() => setSelectedNodeId(null)}
            />
            <g>
              {filtered.edges.map((e) => {
                const src = positionedNodes.get(e.source_node_id);
                const tgt = positionedNodes.get(e.target_node_id);
                if (!src || !tgt) return null;
                const isH = Boolean(activeFocusId && (e.source_node_id === activeFocusId || e.target_node_id === activeFocusId));
                const dimmed = Boolean(activeFocusId && !isH);
                const color = edgeColor(e, isH);
                const mx = (src.x + tgt.x) / 2;
                const my = (src.y + tgt.y) / 2;
                return (
                  <g key={e.id} opacity={dimmed ? 0.14 : isH ? 1 : 0.65}>
                    <line
                      x1={src.x}
                      y1={src.y}
                      x2={tgt.x}
                      y2={tgt.y}
                      stroke={color}
                      strokeWidth={isH || e.edge_type === "CONFLICTS_WITH" ? 2.1 : 1.2}
                      strokeDasharray={e.edge_type === "CONFLICTS_WITH" || e.edge_type === "SUPERSEDES" ? "4 3" : undefined}
                    />
                    {(showEdgeLabels || isH) && (
                      <text x={mx} y={my - 4} textAnchor="middle" fontSize={8.5} fontWeight={700} fill={color} className="pointer-events-none">
                        {e.edge_type}
                      </text>
                    )}
                  </g>
                );
              })}
            </g>
            <g>
              {Array.from(positionedNodes.values()).map((n) => {
                const style = NODE_STYLE[n.node_type] || DEFAULT_NODE_STYLE;
                const isSelected = selectedNodeId === n.id;
                const isConnected = !connectedIds || connectedIds.has(n.id);
                const shortLabel = n.label.length > 26 ? `${n.label.slice(0, 24)}...` : n.label;
                return (
                  <g
                    key={n.id}
                    transform={`translate(${n.x}, ${n.y})`}
                    opacity={isConnected ? (n.valid_to ? 0.55 : 1) : 0.2}
                    className="cursor-pointer"
                    onMouseEnter={() => setHoveredNodeId(n.id)}
                    onMouseLeave={() => setHoveredNodeId(null)}
                    onMouseDown={(ev) => {
                      ev.stopPropagation();
                      dragState.current = { mode: "node", nodeId: n.id, startX: ev.clientX, startY: ev.clientY, origX: n.x, origY: n.y };
                    }}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      setSelectedNodeId(n.id);
                      setEditLabel(n.label);
                      setEditingLabel(false);
                    }}
                  >
                    {isSelected && <circle r={n.radius + 5} fill="none" stroke="#EA580C" strokeWidth={2} strokeDasharray="3 2" />}
                    <circle r={n.radius} fill={style.fill} stroke={style.stroke} strokeWidth={isSelected ? 2.5 : 1.75} />
                    <text textAnchor="middle" dy="0.35em" fontSize={n.radius > 17 ? 9 : 8} fontWeight={700} fill={style.text} className="pointer-events-none uppercase">
                      {n.node_type.slice(0, 3)}
                    </text>
                    <g transform={`translate(0, ${n.radius + 12})`}>
                      <text textAnchor="middle" fontSize={10} fontWeight={isSelected ? 700 : 500} fill="#1C1917" stroke="#FAF9F6" strokeWidth={3} paintOrder="stroke" className="pointer-events-none">
                        {shortLabel}
                      </text>
                    </g>
                  </g>
                );
              })}
            </g>
          </svg>
        )}

        {/* Provenance & Temporal Inspector Drawer */}
        {selectedNode ? (
          <aside data-testid="graph-provenance-drawer" className="w-[360px] shrink-0 border-l border-border-default bg-surface p-4 overflow-y-auto space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge tone={(NODE_STYLE[selectedNode.node_type] || DEFAULT_NODE_STYLE).badgeTone}>{selectedNode.node_type}</Badge>
                  <Badge tone={selectedNode.verification_status === "HUMAN_VERIFIED" ? "green" : "blue"}>{selectedNode.verification_status}</Badge>
                </div>
                {editingLabel ? (
                  <div className="mt-2 flex gap-1.5">
                    <input value={editLabel} onChange={(e) => setEditLabel(e.target.value)} className="flex-1 rounded-btn border border-border-default px-2 py-1 text-xs" />
                    <Button variant="green" className="px-2 py-1 text-[10px]" onClick={async () => { if (onUpdateNodeLabel) await onUpdateNodeLabel(selectedNode.id, editLabel); setEditingLabel(false); }}>Save</Button>
                  </div>
                ) : (
                  <h3 className="mt-2 text-sm font-bold text-ink-primary leading-snug">{selectedNode.label}</h3>
                )}
                <div className="mt-0.5 text-[11px] font-mono text-ink-muted break-all">Canonical: {selectedNode.canonical_id}</div>
              </div>
              <button type="button" onClick={() => setSelectedNodeId(null)} className="text-xs text-ink-muted px-1.5 py-0.5 border border-border-default rounded-btn">Close</button>
            </div>

            <div className="flex gap-1.5">
              {onVerifyNode && (
                <Button variant="green" className="px-2.5 py-1 text-[10px]" onClick={() => onVerifyNode(selectedNode.id)}>
                  <CheckCircle2 className="h-3 w-3" />
                  Verify Entity
                </Button>
              )}
              {onUpdateNodeLabel && (
                <Button variant="outline" className="px-2.5 py-1 text-[10px]" onClick={() => { setEditLabel(selectedNode.label); setEditingLabel(true); }}>
                  Edit Label
                </Button>
              )}
            </div>

            {/* Provenance Citation Box */}
            <div className="rounded-btn border border-border-default bg-canvas p-3 space-y-1.5 text-xs">
              <div className="bb-label-uppercase text-ink-muted">Provenance &amp; Bi-Temporal Metadata</div>
              <div><span className="text-ink-muted">Source:</span> <strong>{selectedNode.source_type}</strong> · Conf {selectedNode.confidence}</div>
              {selectedNode.page_number ? (
                <div><span className="text-ink-muted">Location:</span> <strong>Page {selectedNode.page_number}</strong> (v{selectedNode.document_version})</div>
              ) : null}
              {selectedNode.text_span ? (
                <div className="rounded-btn bg-surface border border-border-subtle p-2 text-[11px] italic text-ink-secondary">
                  &ldquo;{selectedNode.text_span}&rdquo;
                </div>
              ) : null}
              <div className="text-[11px] text-ink-muted">
                Valid: {selectedNode.valid_from ? new Date(selectedNode.valid_from).toLocaleDateString() : "—"} &rarr; {selectedNode.valid_to ? new Date(selectedNode.valid_to).toLocaleDateString() : "Present"}
              </div>
              {selectedNode.aliases.length > 0 && (
                <div className="text-[11px] text-ink-muted">Aliases: {selectedNode.aliases.join(", ")}</div>
              )}
            </div>

            <div>
              <div className="bb-label-uppercase text-ink-muted mb-1">Outgoing ({selectedNeighbors.outgoing.length})</div>
              {selectedNeighbors.outgoing.map(({ edge, node }) => (
                <button key={edge.id} type="button" onClick={() => setSelectedNodeId(node.id)} className="w-full text-left rounded-btn border border-border-subtle bg-canvas p-2 text-xs mb-1">
                  <div className="text-[10px] font-bold uppercase text-accent-orange">{edge.edge_type} &rarr;</div>
                  <div className="font-medium truncate">{node.label}</div>
                </button>
              ))}
            </div>
            <div>
              <div className="bb-label-uppercase text-ink-muted mb-1">Incoming ({selectedNeighbors.incoming.length})</div>
              {selectedNeighbors.incoming.map(({ edge, node }) => (
                <button key={edge.id} type="button" onClick={() => setSelectedNodeId(node.id)} className="w-full text-left rounded-btn border border-border-subtle bg-canvas p-2 text-xs mb-1">
                  <div className="text-[10px] font-bold uppercase text-ink-secondary">&larr; {edge.edge_type}</div>
                  <div className="font-medium truncate">{node.label}</div>
                </button>
              ))}
            </div>
          </aside>
        ) : null}
      </div>
    </div>
  );
}
