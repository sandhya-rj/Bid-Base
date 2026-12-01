"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiMatches } from "@/lib/api";
import type { Pursuit, RankedOpportunity } from "@/lib/types";
import {
  Badge,
  Button,
  ConvergenceBanner,
  LoadingState,
  SectionHeader,
  SurfaceCard,
} from "@/components/ui/Primitives";

export function QualificationView({
  selectedOpportunityId,
  onSelectOpportunity,
  onProceedToSolution,
}: {
  selectedOpportunityId: string | null;
  onSelectOpportunity: (oppId: string) => void;
  onProceedToSolution: (pursuitId: string) => void;
}) {
  const { activeWorkspaceId } = useAuth();
  const [opps, setOpps] = useState<RankedOpportunity[]>([]);
  const [pursuit, setPursuit] = useState<Pursuit | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [rationale, setRationale] = useState(
    "Strong technical alignment and verified compliance posture."
  );
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!activeWorkspaceId) return;
    setLoading(true);
    try {
      const [ranked, pursuits] = await Promise.all([
        apiMatches.ranked(activeWorkspaceId),
        apiMatches.listPursuits(activeWorkspaceId),
      ]);
      setOpps(ranked);
      const targetOppId =
        selectedOpportunityId || (ranked[0]?.opportunity_id ?? null);
      if (targetOppId && !selectedOpportunityId) {
        onSelectOpportunity(targetOppId);
      }
      const found =
        pursuits.find((p) => p.opportunity_id === targetOppId) || null;
      setPursuit(found);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load qualification data");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId, selectedOpportunityId, onSelectOpportunity]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleQualify = async () => {
    if (!activeWorkspaceId || !selectedOpportunityId) return;
    setRunning(true);
    setError(null);
    setMsg(null);
    try {
      const res = await apiMatches.qualify(activeWorkspaceId, selectedOpportunityId);
      setPursuit(res);
      setMsg("Convergence Guard qualification completed and persisted to PRISM + Audit Trail.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Qualification failed");
    } finally {
      setRunning(false);
    }
  };

  const handleDecision = async (decision: "pursue" | "hold" | "no_bid") => {
    if (!activeWorkspaceId || !selectedOpportunityId) return;
    setRunning(true);
    setError(null);
    setMsg(null);
    try {
      const res = await apiMatches.decision(
        activeWorkspaceId,
        selectedOpportunityId,
        decision,
        rationale
      );
      setPursuit(res);
      setMsg(`Decision '${decision.toUpperCase()}' recorded. Pursuit stage: ${res.stage}.`);
      if (decision === "pursue") {
        onProceedToSolution(res.id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to record decision");
    } finally {
      setRunning(false);
    }
  };

  if (loading) return <LoadingState label="Loading Convergence Guard..." />;

  const report = pursuit?.justification_report_json;
  const reqs = report?.requirements || [];

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Stage 4 — Evidence-Backed Qualification & Go/No-Go Gate"
        title="Bid Justification & Convergence Guard"
        description="Deterministic eligibility paired with the 3-branch Convergence Guard (>0.70 Proceed / 0.50–0.70 Critique / <0.50 Escalate)."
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

      <SurfaceCard className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex-1 min-w-[260px]">
          <label className="bb-label-uppercase block text-ink-muted mb-1">
            Target Opportunity
          </label>
          <select
            value={selectedOpportunityId || ""}
            onChange={(e) => onSelectOpportunity(e.target.value)}
            className="w-full rounded-btn border border-border-default bg-surface px-3 py-2 text-xs font-medium"
          >
            {opps.map((o) => (
              <option key={o.opportunity_id} value={o.opportunity_id}>
                [{o.overall_status}] {o.solicitation_number || o.notice_id} — {o.title}
              </option>
            ))}
          </select>
        </div>
        <Button
          variant="primary"
          onClick={handleQualify}
          disabled={running || !selectedOpportunityId}
          data-testid="qualify-btn"
        >
          <ShieldCheck className="h-3.5 w-3.5" />
          {running ? "Evaluating..." : "Run Convergence Guard"}
        </Button>
      </SurfaceCard>

      {pursuit && pursuit.convergence_branch ? (
        <>
          <ConvergenceBanner
            branch={pursuit.convergence_branch}
            confidence={pursuit.confidence_score || "0.0000"}
            retriesUsed={report?.retries_used ?? 0}
            recommendedAction={report?.recommended_action || "human_review"}
          />

          {/* Requirement Verification Table */}
          <SurfaceCard>
            <div className="bb-label-uppercase text-ink-muted">
              Requirement Verification ({reqs.length})
            </div>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border-default text-ink-muted bb-label-uppercase">
                    <th className="py-2 pr-3">ID</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Gap Kind</th>
                    <th className="py-2 pr-3">Requirement</th>
                    <th className="py-2">Rationale</th>
                  </tr>
                </thead>
                <tbody>
                  {reqs.map((r) => (
                    <tr key={r.req_id} className="border-b border-border-subtle">
                      <td className="py-2 pr-3 font-mono font-bold">{r.req_id}</td>
                      <td className="py-2 pr-3">
                        <Badge
                          tone={
                            r.status === "VERIFIED"
                              ? "green"
                              : r.status === "NOT_SATISFIED"
                              ? "red"
                              : r.status === "UNKNOWN"
                              ? "orange"
                              : "purple"
                          }
                        >
                          {r.status}
                        </Badge>
                      </td>
                      <td className="py-2 pr-3 font-mono text-[11px]">{r.gap_kind}</td>
                      <td className="py-2 pr-3 max-w-md">{r.text}</td>
                      <td className="py-2 text-ink-secondary">{r.rationale}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </SurfaceCard>

          {/* Human Go/No-Go Gate */}
          <SurfaceCard dotted accent="blue" className="space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <div className="bb-label-uppercase text-ink-muted">
                  Mandatory Human Decision Gate
                </div>
                <h2 className="mt-0.5 text-base font-bold text-ink-primary">
                  Go / No-Go Capture Decision
                </h2>
              </div>
              {pursuit.go_no_go_decision ? (
                <Badge tone="blue">
                  Current: {pursuit.go_no_go_decision.toUpperCase()} ({pursuit.stage})
                </Badge>
              ) : null}
            </div>
            <div>
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                Decision Rationale
              </label>
              <input
                value={rationale}
                onChange={(e) => setRationale(e.target.value)}
                className="w-full rounded-btn border border-border-default bg-surface px-3 py-2 text-xs"
              />
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <Button
                variant="green"
                disabled={running}
                data-testid="decision-pursue-btn"
                onClick={() => handleDecision("pursue")}
              >
                Pursue (Advance to Solution Prep)
              </Button>
              <Button
                variant="outline"
                disabled={running}
                onClick={() => handleDecision("hold")}
              >
                Hold
              </Button>
              <Button
                variant="danger"
                disabled={running}
                onClick={() => handleDecision("no_bid")}
              >
                No-Bid
              </Button>
            </div>
          </SurfaceCard>
        </>
      ) : null}
    </div>
  );
}
