"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Bookmark, ExternalLink, Search } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiMatches } from "@/lib/api";
import type { RankedOpportunity } from "@/lib/types";
import {
  Badge,
  Button,
  EmptyState,
  LoadingState,
  SectionHeader,
  SurfaceCard,
} from "@/components/ui/Primitives";

export function RankedFeedView({
  onInspectOpportunity,
  onGoToCompany,
  onGoToSources,
}: {
  onInspectOpportunity: (opportunityId: string) => void;
  onGoToCompany: () => void;
  onGoToSources: () => void;
}) {
  const { activeWorkspaceId } = useAuth();
  const [rows, setRows] = useState<RankedOpportunity[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [needsProfile, setNeedsProfile] = useState(false);

  const [q, setQ] = useState("");
  const [naics, setNaics] = useState("");
  const [eligibleOnly, setEligibleOnly] = useState(false);
  const [bookmarkedOnly, setBookmarkedOnly] = useState(false);

  const loadFeed = useCallback(async () => {
    if (!activeWorkspaceId) return;
    setLoading(true);
    setError(null);
    setNeedsProfile(false);
    try {
      const data = await apiMatches.ranked(activeWorkspaceId, {
        q: q || undefined,
        naics: naics || undefined,
        eligible_only: eligibleOnly,
        bookmarked_only: bookmarkedOnly,
      });
      setRows(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setNeedsProfile(true);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load matches");
      }
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId, q, naics, eligibleOnly, bookmarkedOnly]);

  useEffect(() => {
    loadFeed();
  }, [loadFeed]);

  const handleBookmark = async (oppId: string, current: boolean) => {
    if (!activeWorkspaceId) return;
    await apiMatches.toggleBookmark(activeWorkspaceId, oppId, !current);
    await loadFeed();
  };

  if (loading) return <LoadingState label="Ranking opportunities via Hybrid RRF + Eligibility Engine..." />;

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Stage 3 — Hybrid Retrieval & Deterministic Eligibility"
        title="Ranked Opportunity Feed"
        description="BM25 + Dense Vector + Reciprocal Rank Fusion (k=60) + Reranker paired with Strictest-Policy-Wins eligibility."
      />

      {needsProfile ? (
        <EmptyState
          title="Company Profile Required"
          description="Complete Stage 1 Company Onboarding (UEI, NAICS, capabilities) before ranking SAM.gov opportunities."
          action={
            <Button variant="primary" onClick={onGoToCompany}>
              Go to Company Vault
            </Button>
          }
        />
      ) : null}

      {error ? (
        <div className="rounded-card border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-xs text-[#B91C1C]">
          {error}
        </div>
      ) : null}

      {!needsProfile ? (
        <>
          {/* Filter Bar */}
          <SurfaceCard className="p-4">
            <div className="flex flex-wrap items-center gap-3">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="h-3.5 w-3.5 text-ink-muted absolute left-3 top-2.5" />
                <input
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder="Search title, agency, solicitation..."
                  className="w-full rounded-btn border border-border-default pl-8 pr-3 py-2 text-xs"
                />
              </div>
              <input
                value={naics}
                onChange={(e) => setNaics(e.target.value)}
                placeholder="NAICS (e.g. 541511)"
                className="w-36 rounded-btn border border-border-default px-3 py-2 text-xs"
              />
              <label className="inline-flex items-center gap-1.5 text-xs text-ink-secondary">
                <input
                  type="checkbox"
                  checked={eligibleOnly}
                  onChange={(e) => setEligibleOnly(e.target.checked)}
                />
                Eligible Only
              </label>
              <label className="inline-flex items-center gap-1.5 text-xs text-ink-secondary">
                <input
                  type="checkbox"
                  checked={bookmarkedOnly}
                  onChange={(e) => setBookmarkedOnly(e.target.checked)}
                />
                Bookmarked
              </label>
              <Button variant="primary" onClick={loadFeed}>
                Filter
              </Button>
            </div>
          </SurfaceCard>

          {rows.length === 0 ? (
            <EmptyState
              title="No Opportunities Match Current Filters"
              description="Sync live SAM.gov notices in Stage 2 or relax your search filters."
              action={
                <Button variant="green" onClick={onGoToSources}>
                  Sync SAM.gov Notices
                </Button>
              }
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              {rows.map((r) => (
                <SurfaceCard
                  key={r.opportunity_id}
                  dotted
                  accent={r.eligible ? "green" : "orange"}
                  className="flex flex-col justify-between gap-4 hover:shadow-card-hover transition-shadow"
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <span className="font-mono text-[11px] font-semibold text-ink-muted">
                        {r.solicitation_number || r.notice_id}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <Badge tone="blue">
                          Score {r.semantic_score_100}
                        </Badge>
                        <Badge
                          tone={
                            r.overall_status === "ELIGIBLE"
                              ? "green"
                              : r.overall_status === "ELIGIBLE_WITH_WARNINGS"
                              ? "orange"
                              : "red"
                          }
                        >
                          {r.overall_status}
                        </Badge>
                      </div>
                    </div>

                    <h3 className="text-[15px] font-bold leading-snug text-ink-primary">
                      {r.title}
                    </h3>

                    <div className="flex flex-wrap gap-1.5 text-[11px]">
                      {r.agency_name ? (
                        <Badge tone="neutral">{r.agency_name}</Badge>
                      ) : null}
                      {r.naics_code ? (
                        <Badge tone="purple">NAICS {r.naics_code}</Badge>
                      ) : null}
                      {r.set_aside_code ? (
                        <Badge tone="pink">{r.set_aside_code}</Badge>
                      ) : null}
                      <Badge tone="neutral">
                        BM25 #{r.bm25_rank} | Dense #{r.dense_rank} | RRF {r.rrf_score}
                      </Badge>
                    </div>

                    {!r.eligible && r.hard_failures.length > 0 ? (
                      <div className="rounded-btn border border-[#FECACA] bg-[#FEF2F2] p-2.5 text-[11px] text-[#B91C1C] space-y-1">
                        <div className="font-bold uppercase tracking-wider">
                          Mandatory Disqualification(s):
                        </div>
                        {r.hard_failures.map((hf, idx) => (
                          <div key={idx}>• {hf.reason}</div>
                        ))}
                      </div>
                    ) : null}
                  </div>

                  <div className="flex items-center justify-between gap-2 border-t border-border-default pt-3">
                    <div className="text-[11px] text-ink-muted">
                      Due:{" "}
                      {r.response_deadline
                        ? new Date(r.response_deadline).toLocaleDateString()
                        : "Open"}
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        aria-label="Bookmark opportunity"
                        onClick={() => handleBookmark(r.opportunity_id, r.bookmarked)}
                        className="rounded-btn border border-border-default bg-surface p-1.5 text-ink-secondary hover:text-ink-primary"
                      >
                        <Bookmark
                          className={`h-3.5 w-3.5 ${
                            r.bookmarked ? "fill-ink-primary text-ink-primary" : ""
                          }`}
                        />
                      </button>
                      {r.ui_link ? (
                        <a
                          href={r.ui_link}
                          target="_blank"
                          rel="noreferrer"
                          className="rounded-btn border border-border-default bg-surface p-1.5 text-ink-secondary hover:text-ink-primary"
                          title="Open on SAM.gov"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      ) : null}
                      <Button
                        variant="primary"
                        data-testid={`inspect-opp-${r.notice_id}`}
                        onClick={() => onInspectOpportunity(r.opportunity_id)}
                      >
                        Inspect &amp; Qualify
                      </Button>
                    </div>
                  </div>
                </SurfaceCard>
              ))}
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
