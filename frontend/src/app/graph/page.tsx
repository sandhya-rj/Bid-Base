"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Activity, ArrowLeft, RefreshCw, Search } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { apiKg } from "@/lib/api";
import type {
  CanonicalGraphPayload,
  GraphQualityMetrics,
  GraphRagResult,
} from "@/lib/types";
import { AuthView } from "@/components/auth/AuthView";
import {
  type GraphScopeFilter,
  KnowledgeGraphCanvas,
} from "@/components/graph/KnowledgeGraphCanvas";
import { Badge, BidBaseLogo, Button, LoadingState } from "@/components/ui/Primitives";

export default function StandaloneGraphPage() {
  const { user, loading: authLoading, activeWorkspaceId, activeWorkspace, switchWorkspace } =
    useAuth();
  const [graph, setGraph] = useState<CanonicalGraphPayload | null>(null);
  const [quality, setQuality] = useState<GraphQualityMetrics | null>(null);
  const [scope, setScope] = useState<GraphScopeFilter>("all");
  const [includeSuperseded, setIncludeSuperseded] = useState(false);
  const [asOfDate, setAsOfDate] = useState("");
  const [loading, setLoading] = useState(false);
  const [rebuilding, setRebuilding] = useState(false);
  const [showQuality, setShowQuality] = useState(false);
  const [ragQuery, setRagQuery] = useState("");
  const [ragResult, setRagResult] = useState<GraphRagResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadGraph = useCallback(async () => {
    if (!activeWorkspaceId) return;
    setLoading(true);
    setError(null);
    try {
      const [gr, qual] = await Promise.all([
        apiKg.getGraph(activeWorkspaceId, {
          scope,
          as_of: asOfDate ? `${asOfDate}T23:59:59Z` : null,
          include_superseded: includeSuperseded,
        }),
        apiKg.getQuality(activeWorkspaceId),
      ]);
      setGraph(gr);
      setQuality(qual);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Knowledge Graph.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId, scope, asOfDate, includeSuperseded]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  const handleRebuild = async () => {
    if (!activeWorkspaceId) return;
    setRebuilding(true);
    try {
      await apiKg.rebuild(activeWorkspaceId);
      await loadGraph();
    } finally {
      setRebuilding(false);
    }
  };

  const handleRagSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId || !ragQuery.trim()) return;
    const res = await apiKg.queryGraphRag(activeWorkspaceId, ragQuery.trim());
    setRagResult(res);
  };

  if (authLoading) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center p-6">
        <LoadingState label="Loading Canonical Knowledge Graph..." />
      </div>
    );
  }

  if (!user) return <AuthView />;

  return (
    <div className="h-screen flex flex-col bg-canvas text-ink-primary overflow-hidden">
      <header className="h-[56px] shrink-0 border-b border-border-default bg-surface px-5 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <BidBaseLogo />
          <div className="h-5 w-px bg-border-default" />
          <div className="flex items-center gap-2 text-xs text-ink-muted truncate">
            {user.workspaces.length > 1 ? (
              <select
                aria-label="Workspace selector"
                value={activeWorkspace?.workspace_id || ""}
                onChange={(e) => switchWorkspace(e.target.value)}
                className="rounded-btn border border-border-default bg-surface px-2 py-1 text-xs font-medium text-ink-primary"
              >
                {user.workspaces.map((ws) => (
                  <option key={ws.workspace_id} value={ws.workspace_id}>{ws.workspace_name}</option>
                ))}
              </select>
            ) : (
              <span className="font-semibold text-ink-primary">{activeWorkspace?.workspace_name || "Workspace"}</span>
            )}
            <span>/</span>
            <span className="font-semibold text-ink-primary">Canonical Knowledge Graph</span>
          </div>
          {quality ? (
            <Badge tone={quality.missing_provenance_rate_pct === 0 ? "green" : "orange"}>
              Provenance: {100 - quality.missing_provenance_rate_pct}%
            </Badge>
          ) : null}
        </div>

        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={() => setShowQuality((v) => !v)} data-testid="graph-quality-toggle">
            <Activity className="h-3.5 w-3.5" />
            Quality Telemetry
          </Button>
          <Button variant="green" onClick={handleRebuild} disabled={rebuilding} data-testid="graph-rebuild-btn">
            <RefreshCw className={`h-3.5 w-3.5 ${rebuilding ? "animate-spin" : ""}`} />
            {rebuilding ? "Rebuilding..." : "Rebuild & Resolve"}
          </Button>
          <Link href="/company">
            <Button variant="outline">
              <ArrowLeft className="h-3.5 w-3.5" />
              Dashboard
            </Button>
          </Link>
        </div>
      </header>

      {/* GraphRAG Query Bar */}
      <div className="border-b border-border-default bg-sidebar px-5 py-2 flex flex-wrap items-center gap-3">
        <form onSubmit={handleRagSearch} className="flex-1 flex items-center gap-2 min-w-[280px]">
          <Search className="h-3.5 w-3.5 text-ink-muted" />
          <input
            data-testid="graphrag-input"
            value={ragQuery}
            onChange={(e) => setRagQuery(e.target.value)}
            placeholder="GraphRAG Evidence Query (e.g., Which active certifications prove ISO 27001 compliance?)"
            className="flex-1 rounded-btn border border-border-default bg-surface px-3 py-1.5 text-xs"
          />
          <Button type="submit" variant="primary" data-testid="graphrag-submit">Query Proof Paths</Button>
        </form>
      </div>

      {ragResult && (
        <div data-testid="graphrag-results" className="border-b border-border-default bg-[#F0FDF4] px-5 py-2.5 text-xs space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-[#15803D]">{ragResult.summary}</span>
            <button type="button" onClick={() => setRagResult(null)} className="text-ink-muted hover:text-ink-primary">Dismiss</button>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {ragResult.citations.map((c, idx) => (
              <Badge key={`${c.node_id}-${idx}`} tone="green">
                {c.node_type}: {c.label} {c.page_number ? `(p.${c.page_number})` : ""}
              </Badge>
            ))}
          </div>
        </div>
      )}

      {showQuality && quality && (
        <div data-testid="graph-quality-drawer" className="border-b border-border-default bg-surface px-5 py-2.5 grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 text-xs">
          <div className="rounded-btn border border-border-subtle p-2"><div className="text-ink-muted">Doc Coverage</div><strong>{quality.document_processing_coverage_pct}%</strong></div>
          <div className="rounded-btn border border-border-subtle p-2"><div className="text-ink-muted">ER Precision</div><strong>{quality.entity_resolution_precision_pct}%</strong></div>
          <div className="rounded-btn border border-border-subtle p-2"><div className="text-ink-muted">Rel Accuracy</div><strong>{quality.relationship_validation_accuracy_pct}%</strong></div>
          <div className="rounded-btn border border-border-subtle p-2"><div className="text-ink-muted">Orphans</div><strong>{quality.orphaned_entities_count}</strong></div>
          <div className="rounded-btn border border-border-subtle p-2"><div className="text-ink-muted">Missing Prov</div><strong className="text-[#15803D]">{quality.missing_provenance_rate_pct}%</strong></div>
          <div className="rounded-btn border border-border-subtle p-2"><div className="text-ink-muted">Components</div><strong>{quality.disconnected_components_count}</strong></div>
          <div className="rounded-btn border border-border-subtle p-2"><div className="text-ink-muted">Ambiguous ER</div><strong>{quality.unresolved_ambiguous_identities_count}</strong></div>
        </div>
      )}

      <main className="flex-1 min-h-0 p-4 flex flex-col gap-2">
        {error ? (
          <div className="rounded-btn border border-[#FECACA] bg-[#FEF2F2] px-4 py-2 text-xs font-medium text-[#B91C1C]">{error}</div>
        ) : null}

        <KnowledgeGraphCanvas
          graph={graph}
          scope={scope}
          onScopeChange={setScope}
          includeSuperseded={includeSuperseded}
          onToggleSuperseded={() => setIncludeSuperseded((v) => !v)}
          asOfDate={asOfDate}
          onAsOfDateChange={setAsOfDate}
          loading={loading}
          onRefresh={loadGraph}
          onVerifyNode={async (nodeId) => {
            if (!activeWorkspaceId) return;
            await apiKg.updateNode(activeWorkspaceId, nodeId, { verification_status: "HUMAN_VERIFIED" });
            await loadGraph();
          }}
          onUpdateNodeLabel={async (nodeId, label) => {
            if (!activeWorkspaceId) return;
            await apiKg.updateNode(activeWorkspaceId, nodeId, { label });
            await loadGraph();
          }}
          heightClass="flex-1 min-h-0"
        />
      </main>
    </div>
  );
}
