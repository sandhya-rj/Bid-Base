"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, FileCheck2, Lock, Sparkles } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiMatches, apiProposals } from "@/lib/api";
import type { ProposalPackage, Pursuit } from "@/lib/types";
import {
  Badge,
  Button,
  EmptyState,
  KpiTile,
  LoadingState,
  SectionHeader,
  SurfaceCard,
} from "@/components/ui/Primitives";

export function ProposalStudioView({
  selectedPursuitId,
  onSelectPursuit,
  onProceedToPostSubmission,
}: {
  selectedPursuitId: string | null;
  onSelectPursuit: (pursuitId: string) => void;
  onProceedToPostSubmission: (pursuitId: string) => void;
}) {
  const { activeWorkspaceId } = useAuth();
  const [pursuits, setPursuits] = useState<Pursuit[]>([]);
  const [pkg, setPkg] = useState<ProposalPackage | null>(null);
  const [activeSectionKey, setActiveSectionKey] = useState<string>("");
  const [draftContent, setDraftContent] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [savingSection, setSavingSection] = useState(false);
  const [locking, setLocking] = useState(false);
  const [exportingFmt, setExportingFmt] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [checklist, setChecklist] = useState<Record<string, boolean>>({
    compliance_verified: true,
    pricing_verified: true,
    citations_verified: true,
    human_portal_submission_acknowledged: true,
  });
  const [approvalNotes, setApprovalNotes] = useState(
    "Verified all citations, pricing math, and compliance matrix. Ready for human portal submission."
  );

  const activePursuitId = selectedPursuitId || pursuits[0]?.id || null;

  const loadPursuits = useCallback(async () => {
    if (!activeWorkspaceId) return;
    try {
      const list = await apiMatches.listPursuits(activeWorkspaceId);
      setPursuits(list);
      if (!selectedPursuitId && list[0]) {
        onSelectPursuit(list[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load pursuits");
    }
  }, [activeWorkspaceId, selectedPursuitId, onSelectPursuit]);

  const loadProposal = useCallback(async () => {
    if (!activeWorkspaceId || !activePursuitId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await apiProposals.get(activeWorkspaceId, activePursuitId);
      setPkg(data);
      const keys = Object.keys(data.sections_json || {});
      if (keys.length > 0) {
        const key = keys.includes(activeSectionKey) ? activeSectionKey : keys[0];
        setActiveSectionKey(key);
        setDraftContent(data.sections_json[key]?.content ?? "");
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setPkg(null);
      } else {
        setError(err instanceof ApiError ? err.message : "Failed to load proposal");
      }
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId, activePursuitId, activeSectionKey]);

  useEffect(() => {
    void loadPursuits();
  }, [loadPursuits]);

  useEffect(() => {
    void loadProposal();
  }, [loadProposal]);

  async function handleGenerate() {
    if (!activeWorkspaceId || !activePursuitId) return;
    setGenerating(true);
    setError(null);
    setNotice(null);
    try {
      const data = await apiProposals.generate(activeWorkspaceId, activePursuitId);
      setPkg(data);
      const firstKey = Object.keys(data.sections_json || {})[0] ?? "";
      setActiveSectionKey(firstKey);
      setDraftContent(firstKey ? data.sections_json[firstKey]?.content ?? "" : "");
      setNotice(`Generated Proposal v${data.version_number} with inline [CIT:...] & [GAP:...] markers.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to generate proposal");
    } finally {
      setGenerating(false);
    }
  }

  async function handleSaveSection() {
    if (!activeWorkspaceId || !activePursuitId || !activeSectionKey) return;
    setSavingSection(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiProposals.editSection(
        activeWorkspaceId,
        activePursuitId,
        activeSectionKey,
        draftContent
      );
      setPkg(updated);
      setNotice(`Saved section "${updated.sections_json[activeSectionKey]?.title ?? activeSectionKey}".`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save section");
    } finally {
      setSavingSection(false);
    }
  }

  async function handleApproveLock() {
    if (!activeWorkspaceId || !activePursuitId) return;
    setLocking(true);
    setError(null);
    setNotice(null);
    try {
      const locked = await apiProposals.approveLock(
        activeWorkspaceId,
        activePursuitId,
        checklist,
        approvalNotes
      );
      setPkg(locked);
      setNotice(`Proposal approved & cryptographically locked (SHA-256: ${locked.lock_sha256?.slice(0, 16)}...).`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to approve & lock proposal");
    } finally {
      setLocking(false);
    }
  }

  async function handleExport(fmt: "docx" | "pdf" | "xlsx") {
    if (!activeWorkspaceId || !activePursuitId) return;
    setExportingFmt(fmt);
    setError(null);
    try {
      const blob = await apiProposals.downloadExport(activeWorkspaceId, activePursuitId, fmt);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `bidbase_proposal_${activePursuitId.slice(0, 8)}.${fmt}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to export ${fmt.toUpperCase()}`);
    } finally {
      setExportingFmt(null);
    }
  }

  if (loading) return <LoadingState label="Loading Stage 6–7 Proposal Studio..." />;

  const isLocked = pkg?.status === "approved_locked" || pkg?.status === "submitted";
  const sectionKeys = Object.keys(pkg?.sections_json ?? {});
  const evalReport = pkg?.evaluator_report_json;

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Stage 6–7 · Cited Proposal Studio, Approval Lock & Export"
        subtitle="Draft inline-cited proposal sections, inspect compliance matrix & evaluator checks, lock SHA-256 package, and export DOCX/PDF/XLSX for manual portal submission."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {pursuits.length > 0 && (
              <select
                value={activePursuitId ?? ""}
                onChange={(e) => onSelectPursuit(e.target.value)}
                className="rounded-lg border border-border-hairline bg-surface px-3 py-1.5 text-xs text-ink-primary"
              >
                {pursuits.map((p) => (
                  <option key={p.id} value={p.id}>
                    Pursuit {p.id.slice(0, 8)} · {p.stage}
                  </option>
                ))}
              </select>
            )}
            <Button
              data-testid="generate-proposal-btn"
              onClick={handleGenerate}
              disabled={!activePursuitId || generating || isLocked}
            >
              <Sparkles className="h-3.5 w-3.5" />
              {generating ? "Generating..." : pkg ? "Regenerate Package" : "Generate Cited Proposal"}
            </Button>
            {activePursuitId && (
              <Button variant="secondary" onClick={() => onProceedToPostSubmission(activePursuitId)}>
                Post-Submission Tracking →
              </Button>
            )}
          </div>
        }
      />

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
          {notice}
        </div>
      )}

      {!activePursuitId ? (
        <EmptyState
          title="No active pursuit selected"
          description="Select or qualify a pursuit first to open the Proposal Studio."
        />
      ) : !pkg ? (
        <EmptyState
          title="No proposal package generated yet"
          description="Click Generate Cited Proposal to synthesize the 5-section proposal with [CIT:...] and [GAP:...] markers."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiTile
              label="Package Status"
              value={pkg.status.toUpperCase()}
              hint={`Version ${pkg.version_number}`}
            />
            <KpiTile
              label="Evaluator Score"
              value={evalReport?.overall_score_100 ? `${evalReport.overall_score_100}/100` : "—"}
              hint={evalReport?.ready_for_approval ? "Ready for approval" : "Review checks"}
            />
            <KpiTile label="Inline Citations" value={String(evalReport?.citation_count ?? 0)} />
            <KpiTile label="Explicit Gaps" value={String(evalReport?.explicit_gap_count ?? 0)} />
          </div>

          {/* Export Bar */}
          <SurfaceCard className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-xs font-semibold text-ink-primary">
                Submission-Ready Package Exports
              </p>
              <p className="text-[11px] text-ink-muted">
                Human-in-the-loop required: Bid Base exports files for manual upload on SAM.gov /
                government portals.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {(["docx", "pdf", "xlsx"] as const).map((fmt) => (
                <Button
                  key={fmt}
                  size="sm"
                  variant="secondary"
                  data-testid={`export-${fmt}-btn`}
                  disabled={exportingFmt !== null}
                  onClick={() => handleExport(fmt)}
                >
                  <Download className="h-3.5 w-3.5" />
                  {exportingFmt === fmt ? `Exporting ${fmt.toUpperCase()}...` : `Export ${fmt.toUpperCase()}`}
                </Button>
              ))}
            </div>
          </SurfaceCard>

          {/* 5-Section Cited Proposal Editor */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <SurfaceCard className="lg:col-span-4 space-y-2">
              <h2 className="text-sm font-semibold text-ink-primary mb-2">Proposal Sections</h2>
              {sectionKeys.map((key) => {
                const sec = pkg.sections_json[key];
                const active = key === activeSectionKey;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => {
                      setActiveSectionKey(key);
                      setDraftContent(sec.content);
                    }}
                    className={`w-full rounded-lg border px-3 py-2 text-left text-xs transition ${
                      active
                        ? "border-accent-blue bg-sky-50 text-ink-primary font-medium"
                        : "border-border-hairline bg-surface text-ink-secondary hover:bg-slate-50"
                    }`}
                  >
                    <div>{sec.title}</div>
                    <div className="text-[11px] text-ink-muted mt-0.5">
                      {sec.citations?.length ?? 0} citations
                    </div>
                  </button>
                );
              })}
            </SurfaceCard>

            <SurfaceCard className="lg:col-span-8 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink-primary">
                  {pkg.sections_json[activeSectionKey]?.title ?? "Section Editor"}
                </h2>
                {isLocked ? (
                  <Badge tone="success">LOCKED · SHA-256</Badge>
                ) : (
                  <Button
                    size="sm"
                    onClick={handleSaveSection}
                    disabled={savingSection || !activeSectionKey}
                  >
                    {savingSection ? "Saving..." : "Save Section"}
                  </Button>
                )}
              </div>
              <textarea
                rows={14}
                value={draftContent}
                disabled={isLocked}
                onChange={(e) => setDraftContent(e.target.value)}
                className="w-full rounded-lg border border-border-hairline bg-surface p-3 font-mono text-xs text-ink-primary disabled:bg-slate-50"
              />
            </SurfaceCard>
          </div>

          {/* Evaluator & Compliance Matrix */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <SurfaceCard>
              <h2 className="text-sm font-semibold text-ink-primary mb-3">
                Hybrid Evaluator Checks
              </h2>
              <div className="space-y-2">
                {(evalReport?.deterministic_checks ?? []).map((chk, idx) => (
                  <div
                    key={idx}
                    className="flex items-start justify-between gap-2 rounded-lg border border-border-hairline p-2.5 text-xs"
                  >
                    <div>
                      <div className="font-medium text-ink-primary">{chk.check_name}</div>
                      <div className="text-ink-muted">{chk.details}</div>
                    </div>
                    <Badge tone={chk.passed ? "success" : "danger"}>
                      {chk.passed ? "PASS" : "FAIL"}
                    </Badge>
                  </div>
                ))}
              </div>
            </SurfaceCard>

            <SurfaceCard>
              <h2 className="text-sm font-semibold text-ink-primary mb-3">
                Human-in-the-Loop Approval &amp; SHA-256 Lock
              </h2>
              {pkg.lock_sha256 ? (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800 space-y-1">
                  <div className="flex items-center gap-1.5 font-semibold">
                    <FileCheck2 className="h-4 w-4" />
                    Approved &amp; Cryptographically Locked
                  </div>
                  <div className="font-mono break-all text-[11px]">
                    lock_sha256: {pkg.lock_sha256}
                  </div>
                </div>
              ) : (
                <div className="space-y-3 text-xs">
                  {Object.entries(checklist).map(([key, val]) => (
                    <label key={key} className="flex items-center gap-2 text-ink-secondary">
                      <input
                        type="checkbox"
                        checked={val}
                        onChange={(e) =>
                          setChecklist((prev) => ({ ...prev, [key]: e.target.checked }))
                        }
                      />
                      <span className="font-mono">{key}</span>
                    </label>
                  ))}
                  <textarea
                    rows={2}
                    value={approvalNotes}
                    onChange={(e) => setApprovalNotes(e.target.value)}
                    className="w-full rounded border border-border-hairline p-2 text-xs"
                    placeholder="Approval notes..."
                  />
                  <Button
                    data-testid="approve-lock-btn"
                    onClick={handleApproveLock}
                    disabled={locking}
                  >
                    <Lock className="h-3.5 w-3.5" />
                    {locking ? "Locking..." : "Approve & Lock Package (SHA-256)"}
                  </Button>
                </div>
              )}
            </SurfaceCard>
          </div>
        </>
      )}
    </div>
  );
}
