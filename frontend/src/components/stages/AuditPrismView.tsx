"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiAudit } from "@/lib/api";
import type { AuditRecord, AuditVerifyResult, DerivedAssessment, PrismFact } from "@/lib/types";
import {
  Badge,
  Button,
  KpiTile,
  LoadingState,
  SectionHeader,
  SurfaceCard,
} from "@/components/ui/Primitives";

export function AuditPrismView() {
  const { activeWorkspaceId } = useAuth();
  const [records, setRecords] = useState<AuditRecord[]>([]);
  const [facts, setFacts] = useState<PrismFact[]>([]);
  const [assessments, setAssessments] = useState<DerivedAssessment[]>([]);
  const [verifyResult, setVerifyResult] = useState<AuditVerifyResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (!activeWorkspaceId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [recList, factList, assessList] = await Promise.all([
        apiAudit.list(activeWorkspaceId),
        apiAudit.prismFacts(activeWorkspaceId),
        apiAudit.prismAssessments(activeWorkspaceId),
      ]);
      setRecords(recList);
      setFacts(factList);
      setAssessments(assessList);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Audit & PRISM records");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleVerifyChain() {
    if (!activeWorkspaceId) return;
    setVerifying(true);
    setError(null);
    try {
      const res = await apiAudit.verify(activeWorkspaceId);
      setVerifyResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Audit chain verification failed");
    } finally {
      setVerifying(false);
    }
  }

  if (loading) return <LoadingState label="Loading SHA-256 Audit Chain & PRISM State..." />;

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Governance · Cryptographic Audit"
        title="Immutable SHA-256 Audit Chain & PRISM State"
        description="Cryptographically chained decision logs, verified source facts, and convergence-guarded derived assessments."
        actions={
          <Button onClick={handleVerifyChain} disabled={verifying}>
            <ShieldCheck className="h-3.5 w-3.5" />
            {verifying ? "Verifying Chain..." : "Verify SHA-256 Audit Chain"}
          </Button>
        }
      />

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {verifyResult && (
        <div
          className={`rounded-lg border px-4 py-3 text-xs flex items-center justify-between ${
            verifyResult.valid
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-red-200 bg-red-50 text-red-800"
          }`}
        >
          <span>
            {verifyResult.valid
              ? `SHA-256 Audit Chain Verified: ${verifyResult.checked_count} records intact from GENESIS.`
              : `Chain break detected at ${verifyResult.broken_record_id}: ${verifyResult.reason ?? "hash mismatch"}`}
          </span>
          <Badge tone={verifyResult.valid ? "green" : "red"}>
            {verifyResult.valid ? "CHAIN VALID" : "BROKEN"}
          </Badge>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <KpiTile label="Audit Records" value={String(records.length)} />
        <KpiTile label="PRISM Verified Facts" value={String(facts.length)} />
        <KpiTile label="Derived Assessments" value={String(assessments.length)} />
      </div>

      <SurfaceCard>
        <h2 className="text-sm font-semibold text-ink-primary mb-3">
          Immutable Audit Chain ({records.length})
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-border-default text-ink-muted">
                <th className="py-2 pr-3 font-medium">Action</th>
                <th className="py-2 pr-3 font-medium">Entity</th>
                <th className="py-2 pr-3 font-medium">Named Rule</th>
                <th className="py-2 font-medium">Record SHA-256</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-default">
              {records.map((rec) => (
                <tr key={rec.id}>
                  <td className="py-2 pr-3 font-medium text-ink-primary">{rec.action}</td>
                  <td className="py-2 pr-3 text-ink-secondary">{rec.entity_type}</td>
                  <td className="py-2 pr-3 font-mono text-[11px]">{rec.named_rule}</td>
                  <td className="py-2 font-mono text-[11px] text-ink-muted">
                    {rec.record_sha256.slice(0, 20)}...
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SurfaceCard>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <SurfaceCard>
          <h2 className="text-sm font-semibold text-ink-primary mb-3">
            PRISM Verified Facts ({facts.length})
          </h2>
          <div className="space-y-2 max-h-80 overflow-y-auto">
            {facts.map((f) => (
              <div key={f.id} className="rounded border border-border-default p-2.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-medium text-ink-primary">{f.fact_key}</span>
                  <Badge tone="blue">{f.fact_class}</Badge>
                </div>
                <div className="text-[11px] text-ink-muted mt-1">
                  {f.authority_status} · {f.content_sha256.slice(0, 16)}...
                </div>
              </div>
            ))}
          </div>
        </SurfaceCard>

        <SurfaceCard>
          <h2 className="text-sm font-semibold text-ink-primary mb-3">
            Derived Assessments ({assessments.length})
          </h2>
          <div className="space-y-2 max-h-80 overflow-y-auto">
            {assessments.map((a) => (
              <div key={a.id} className="rounded border border-border-default p-2.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-medium text-ink-primary">{a.assessment_type}</span>
                  {a.convergence_branch && <Badge tone="neutral">{a.convergence_branch}</Badge>}
                </div>
                <div className="text-[11px] text-ink-muted mt-1">
                  Rule: {a.named_rule ?? "—"} · Confidence: {a.confidence_score ?? "—"}
                </div>
              </div>
            ))}
          </div>
        </SurfaceCard>
      </div>
    </div>
  );
}
