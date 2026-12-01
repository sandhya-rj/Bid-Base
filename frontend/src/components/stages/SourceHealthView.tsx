"use client";

import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiSources } from "@/lib/api";
import type { KnowledgeGraph, SourceHealth } from "@/lib/types";
import {
  Badge,
  Button,
  KpiTile,
  LoadingState,
  SectionHeader,
  SurfaceCard,
} from "@/components/ui/Primitives";

export function SourceHealthView({
  onSyncComplete,
}: {
  onSyncComplete?: (lastSyncAt: string | null) => void;
}) {
  const { activeWorkspaceId } = useAuth();
  const [health, setHealth] = useState<SourceHealth | null>(null);
  const [oppGraph, setOppGraph] = useState<KnowledgeGraph | null>(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Monitoring config
  const [mode, setMode] = useState("auto");
  const [naics, setNaics] = useState("541511");
  const [keywords, setKeywords] = useState("cloud");
  const [setAsides, setSetAsides] = useState("");
  const [daysBack, setDaysBack] = useState(30);
  const [maxRecords, setMaxRecords] = useState(10);

  const loadHealth = useCallback(async () => {
    if (!activeWorkspaceId) return;
    setLoading(true);
    try {
      const [h, g] = await Promise.all([
        apiSources.getHealth(activeWorkspaceId),
        apiSources.getOpportunityGraph(activeWorkspaceId),
      ]);
      setHealth(h);
      setOppGraph(g);
      setMode(h.mode || "auto");
      onSyncComplete?.(h.last_sync_timestamp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load source health");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId, onSyncComplete]);

  useEffect(() => {
    loadHealth();
  }, [loadHealth]);

  const splitCsv = (s: string) =>
    s
      .split(",")
      .map((x) => x.trim())
      .filter(Boolean);

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId) return;
    setError(null);
    setMsg(null);
    try {
      await apiSources.upsertConfig(activeWorkspaceId, {
        mode,
        naics_filters: splitCsv(naics),
        keyword_filters: splitCsv(keywords),
        set_aside_filters: splitCsv(setAsides),
        posted_days_back: Number(daysBack),
        daily_quota_limit: 1000,
        max_records_per_sync: Number(maxRecords),
        is_enabled: true,
      });
      setMsg("SAM.gov monitoring filters saved.");
      await loadHealth();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save config");
    }
  };

  const handleSyncNow = async () => {
    if (!activeWorkspaceId) return;
    setSyncing(true);
    setError(null);
    setMsg(null);
    try {
      const run = await apiSources.triggerSync(activeWorkspaceId, {
        mode,
        max_records: Number(maxRecords),
        fetch_attachments: true,
      });
      setMsg(
        `Sync ${run.status}: ${run.notices_seen} seen, ${run.notices_new} new, ` +
          `${run.amendments_detected} amendments, ${run.attachments_fetched} attachments.`
      );
      await loadHealth();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sync failed");
    } finally {
      setSyncing(false);
    }
  };

  if (loading) return <LoadingState label="Loading SAM.gov Source Health..." />;

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Stage 2 — Continuous Multi-Portal Monitoring"
        title="SAM.gov Source Health Console"
        description="Configure resumable SAM.gov ingestion filters, track daily quota, and inspect amendment diffs."
        actions={
          <Button
            variant="green"
            onClick={handleSyncNow}
            disabled={syncing}
            data-testid="sam-sync-btn"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
            {syncing ? "Syncing SAM.gov..." : "Sync SAM.gov Now"}
          </Button>
        }
      />

      {msg ? (
        <div className="rounded-card border border-[#BBF7D0] bg-[#F0FDF4] px-4 py-2.5 text-xs font-medium text-[#15803D]">
          {msg}
        </div>
      ) : null}
      {error ? (
        <div className="rounded-card border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#B91C1C]">
          {error}
        </div>
      ) : null}

      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <KpiTile
          label="Source Status"
          value={health?.status.toUpperCase() || "NEVER_RUN"}
          sub={health?.mode}
          tone={health?.status === "healthy" ? "green" : "orange"}
        />
        <KpiTile
          label="Last Sync"
          value={
            health?.last_sync_timestamp
              ? new Date(health.last_sync_timestamp).toLocaleTimeString()
              : "Never"
          }
          tone="blue"
        />
        <KpiTile
          label="Daily Quota"
          value={`${health?.requests_spent_today || 0} / ${health?.daily_quota_limit || 1000}`}
          sub={`${health?.quota_remaining ?? 1000} left`}
          tone="neutral"
        />
        <KpiTile
          label="Opportunities"
          value={health?.total_opportunities || 0}
          sub={`${health?.active_opportunities || 0} active`}
          tone="purple"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <SurfaceCard className="lg:col-span-5">
          <div className="bb-label-uppercase text-ink-muted">Monitor Filters</div>
          <h2 className="mt-1 text-base font-bold text-ink-primary">
            SAM.gov Ingestion Configuration
          </h2>
          <form onSubmit={handleSaveConfig} className="mt-4 space-y-3 text-xs">
            <div>
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                Source Mode
              </label>
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value)}
                className="w-full rounded-btn border border-border-default bg-surface px-3 py-2 text-xs"
              >
                <option value="auto">auto (API v2 -&gt; Public Search -&gt; Bulk CSV)</option>
                <option value="public_search">public_search (No API Key)</option>
                <option value="bulk_csv">bulk_csv (Data Services CSV)</option>
                <option value="api_v2">api_v2 (Keyed SAM.gov v2)</option>
              </select>
            </div>
            <div>
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                NAICS Filters
              </label>
              <input
                value={naics}
                onChange={(e) => setNaics(e.target.value)}
                className="w-full rounded-btn border border-border-default px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                Keyword Filters
              </label>
              <input
                value={keywords}
                onChange={(e) => setKeywords(e.target.value)}
                className="w-full rounded-btn border border-border-default px-3 py-2 text-xs"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="bb-label-uppercase block text-ink-secondary mb-1">
                  Posted Days Back
                </label>
                <input
                  type="number"
                  min={1}
                  max={365}
                  value={daysBack}
                  onChange={(e) => setDaysBack(Number(e.target.value))}
                  className="w-full rounded-btn border border-border-default px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="bb-label-uppercase block text-ink-secondary mb-1">
                  Max Records / Sync
                </label>
                <input
                  type="number"
                  min={1}
                  max={200}
                  value={maxRecords}
                  onChange={(e) => setMaxRecords(Number(e.target.value))}
                  className="w-full rounded-btn border border-border-default px-3 py-2 text-xs"
                />
              </div>
            </div>
            <Button type="submit" variant="primary" className="w-full">
              Save Monitoring Config
            </Button>
          </form>
        </SurfaceCard>

        <SurfaceCard className="lg:col-span-7">
          <div className="bb-label-uppercase text-ink-muted">Telemetry</div>
          <h2 className="mt-1 text-base font-bold text-ink-primary">
            Recent Ingestion Runs &amp; Opportunity Graph ({oppGraph?.node_count || 0} Nodes)
          </h2>
          {health && health.recent_runs.length > 0 ? (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border-default text-ink-muted bb-label-uppercase">
                    <th className="py-2 pr-3">Mode</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Seen</th>
                    <th className="py-2 pr-3">New</th>
                    <th className="py-2 pr-3">Amend</th>
                    <th className="py-2">Started</th>
                  </tr>
                </thead>
                <tbody>
                  {health.recent_runs.map((r) => (
                    <tr key={r.id} className="border-b border-border-subtle">
                      <td className="py-2 pr-3 font-mono">{r.mode}</td>
                      <td className="py-2 pr-3">
                        <Badge tone={r.status === "completed" ? "green" : "red"}>
                          {r.status}
                        </Badge>
                      </td>
                      <td className="py-2 pr-3">{r.notices_seen}</td>
                      <td className="py-2 pr-3">{r.notices_new}</td>
                      <td className="py-2 pr-3">{r.amendments_detected}</td>
                      <td className="py-2 text-ink-muted">
                        {new Date(r.started_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="mt-4 text-xs text-ink-secondary">
              No ingestion runs recorded yet. Click &ldquo;Sync SAM.gov Now&rdquo; to ingest live notices.
            </p>
          )}
        </SurfaceCard>
      </div>
    </div>
  );
}
