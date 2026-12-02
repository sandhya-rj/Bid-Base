"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { apiCompany, apiSources } from "@/lib/api";
import type { KnowledgeGraph } from "@/lib/types";
import { AuthView } from "@/components/auth/AuthView";
import { KnowledgeGraphCanvas } from "@/components/graph/KnowledgeGraphCanvas";
import { Badge, BidBaseLogo, Button, LoadingState } from "@/components/ui/Primitives";

export default function StandaloneGraphPage() {
  const { user, loading: authLoading, activeWorkspaceId, activeWorkspace, switchWorkspace } =
    useAuth();
  const [companyGraph, setCompanyGraph] = useState<KnowledgeGraph | null>(null);
  const [opportunityGraph, setOpportunityGraph] = useState<KnowledgeGraph | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadGraphs = useCallback(async () => {
    if (!activeWorkspaceId) return;
    setLoading(true);
    setError(null);
    try {
      const [comp, opp] = await Promise.all([
        apiCompany.getGraph(activeWorkspaceId),
        apiSources.getOpportunityGraph(activeWorkspaceId),
      ]);
      setCompanyGraph(comp);
      setOpportunityGraph(opp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Knowledge Graph.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId]);

  useEffect(() => {
    loadGraphs();
  }, [loadGraphs]);

  if (authLoading) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center p-6">
        <LoadingState label="Loading Knowledge Graph..." />
      </div>
    );
  }

  if (!user) {
    return <AuthView />;
  }

  return (
    <div className="h-screen flex flex-col bg-canvas text-ink-primary overflow-hidden">
      <header className="h-[56px] shrink-0 border-b border-border-default bg-surface px-5 flex items-center justify-between gap-4">
        <div className="flex items-center gap-4 min-w-0">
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
                  <option key={ws.workspace_id} value={ws.workspace_id}>
                    {ws.workspace_name}
                  </option>
                ))}
              </select>
            ) : (
              <span className="font-semibold text-ink-primary">
                {activeWorkspace?.workspace_name || "Workspace"}
              </span>
            )}
            <span>/</span>
            <span className="font-semibold text-ink-primary">Knowledge Graph</span>
          </div>
          <Badge tone="purple">
            Company: {companyGraph?.node_count ?? 0}N · Opportunity:{" "}
            {opportunityGraph?.node_count ?? 0}N
          </Badge>
        </div>

        <Link href="/">
          <Button variant="outline">
            <ArrowLeft className="h-3.5 w-3.5" />
            Workbench
          </Button>
        </Link>
      </header>

      <main className="flex-1 min-h-0 p-4 flex flex-col gap-2">
        {error ? (
          <div className="rounded-btn border border-[#FECACA] bg-[#FEF2F2] px-4 py-2 text-xs font-medium text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        <KnowledgeGraphCanvas
          companyGraph={companyGraph}
          opportunityGraph={opportunityGraph}
          loading={loading}
          onRefresh={loadGraphs}
          heightClass="flex-1 min-h-0"
        />
      </main>
    </div>
  );
}
