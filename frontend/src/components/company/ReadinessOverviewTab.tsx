"use client";

import React from "react";
import Link from "next/link";
import { Network, Sparkles } from "lucide-react";
import type { EnterpriseReadiness, GraphQualityMetrics } from "@/lib/types";
import { Badge, Button, KpiTile, SurfaceCard } from "@/components/ui/Primitives";

export function ReadinessOverviewTab({
  readiness,
  quality,
  onOpenConflictsTab,
}: {
  readiness: EnterpriseReadiness | null;
  quality: GraphQualityMetrics | null;
  onOpenConflictsTab: () => void;
}) {
  return (
    <div className="space-y-6">
      {/* 6 Independent Readiness Indicators (zero arbitrary 100/100 score) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        <KpiTile
          label="1. Profile Completeness"
          value={`${readiness?.profile_completeness_pct ?? 0}%`}
          sub="Weighted across 8 onboarding stages"
          tone={(readiness?.profile_completeness_pct ?? 0) >= 85 ? "green" : "blue"}
        />
        <KpiTile
          label="2. Legal Identity Verification"
          value={readiness?.legal_identity_verification ?? "UNVERIFIED"}
          sub={
            readiness
              ? `UEI: ${readiness.legal_identity_checks.uei_valid ? "OK" : "NO"} · CAGE: ${readiness.legal_identity_checks.cage_valid ? "OK" : "NO"} · SAM: ${readiness.legal_identity_checks.sam_active ? "OK" : "NO"}`
              : undefined
          }
          tone={
            readiness?.legal_identity_verification === "VERIFIED"
              ? "green"
              : readiness?.legal_identity_verification === "PARTIAL"
              ? "orange"
              : "red"
          }
        />
        <KpiTile
          label="3. Document Verification Coverage"
          value={`${readiness?.document_verification_coverage_pct ?? 0}%`}
          sub={`${readiness?.counts?.documents ?? 0} active encrypted doc(s)`}
          tone={(readiness?.document_verification_coverage_pct ?? 0) >= 90 ? "green" : "orange"}
        />
        <KpiTile
          label="4. Evidence-Backed Claim Coverage"
          value={`${readiness?.evidence_backed_claim_coverage_pct ?? 0}%`}
          sub="Claims grounded in page-level provenance"
          tone={(readiness?.evidence_backed_claim_coverage_pct ?? 0) >= 80 ? "green" : "purple"}
        />
        <KpiTile
          label="5. Deterministic Compliance Readiness"
          value={readiness?.deterministic_compliance_readiness ?? "FAIL"}
          sub={`${readiness?.expiry_warnings?.length ?? 0} expiry warning(s)`}
          tone={
            readiness?.deterministic_compliance_readiness === "PASS"
              ? "green"
              : readiness?.deterministic_compliance_readiness === "WARN"
              ? "orange"
              : "red"
          }
        />
        <div
          role="button"
          tabIndex={0}
          onClick={onOpenConflictsTab}
          onKeyDown={(e) => { if (e.key === "Enter") onOpenConflictsTab(); }}
          className="cursor-pointer"
        >
          <KpiTile
            label="6. Unresolved Conflicts & Ambiguities"
            value={readiness?.unresolved_conflicts_and_ambiguities_count ?? 0}
            sub={`${readiness?.open_conflicts_count ?? 0} conflict(s) · ${readiness?.pending_entity_resolutions_count ?? 0} ER pair(s)`}
            tone={(readiness?.unresolved_conflicts_and_ambiguities_count ?? 0) > 0 ? "red" : "green"}
          />
        </div>
      </div>

      {/* Deterministic Compliance Policy Rules + Expiry Alerts */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <SurfaceCard className="lg:col-span-7 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <div className="bb-label-uppercase text-ink-muted">Deterministic Policy Rules</div>
              <h3 className="text-base font-bold text-ink-primary">Readiness Evaluation Breakdown</h3>
            </div>
            <Link href="/onboarding">
              <Button variant="outline">
                <Sparkles className="h-3.5 w-3.5" />
                Guided Onboarding
              </Button>
            </Link>
          </div>
          <div className="space-y-2 text-xs">
            {(readiness?.compliance_rule_results || []).map((r) => (
              <div key={r.rule_code} className="flex items-start justify-between gap-3 border-b border-border-subtle py-2">
                <div>
                  <div className="font-semibold text-ink-primary">{r.rule_name}</div>
                  <div className="text-ink-muted mt-0.5">{r.detail}</div>
                </div>
                <Badge tone={r.status === "PASS" ? "green" : r.status === "WARN" ? "orange" : "red"}>
                  {r.status}
                </Badge>
              </div>
            ))}
          </div>
        </SurfaceCard>

        {/* Graph-Quality Health Summary Card */}
        <SurfaceCard dotted accent="purple" className="lg:col-span-5 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <div className="bb-label-uppercase text-ink-muted">Graph-Quality Engine</div>
              <h3 className="text-base font-bold text-ink-primary">Canonical Knowledge Graph Health</h3>
            </div>
            <Link href="/graph">
              <Button variant="primary" data-testid="overview-open-graph-btn">
                <Network className="h-3.5 w-3.5" />
                Open Graph
              </Button>
            </Link>
          </div>
          {quality ? (
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-btn border border-border-default bg-surface p-2.5">
                <div className="text-ink-muted">Doc Processing</div>
                <div className="font-bold text-ink-primary mt-0.5">{quality.document_processing_coverage_pct}%</div>
              </div>
              <div className="rounded-btn border border-border-default bg-surface p-2.5">
                <div className="text-ink-muted">Missing Provenance</div>
                <div className="font-bold text-[#15803D] mt-0.5">{quality.missing_provenance_rate_pct}%</div>
              </div>
              <div className="rounded-btn border border-border-default bg-surface p-2.5">
                <div className="text-ink-muted">ER Precision</div>
                <div className="font-bold text-ink-primary mt-0.5">{quality.entity_resolution_precision_pct}%</div>
              </div>
              <div className="rounded-btn border border-border-default bg-surface p-2.5">
                <div className="text-ink-muted">Duplicate Reduction</div>
                <div className="font-bold text-ink-primary mt-0.5">{quality.duplicate_reduction_rate_pct}%</div>
              </div>
              <div className="rounded-btn border border-border-default bg-surface p-2.5">
                <div className="text-ink-muted">Orphans / Components</div>
                <div className="font-bold text-ink-primary mt-0.5">{quality.orphaned_entities_count} / {quality.disconnected_components_count}</div>
              </div>
              <div className="rounded-btn border border-border-default bg-surface p-2.5">
                <div className="text-ink-muted">Active Nodes / Edges</div>
                <div className="font-bold text-ink-primary mt-0.5">{quality.active_node_count}N / {quality.active_edge_count}E</div>
              </div>
            </div>
          ) : (
            <p className="text-xs text-ink-muted">Rebuild the Knowledge Graph to compute quality metrics.</p>
          )}
        </SurfaceCard>
      </div>
    </div>
  );
}
