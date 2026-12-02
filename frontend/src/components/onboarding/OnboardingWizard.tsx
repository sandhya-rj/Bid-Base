"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  FileText,
  Network,
  ShieldCheck,
  Sparkles,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiOnboarding, apiKg } from "@/lib/api";
import type {
  CompanyAddress,
  CompanyClassification,
  CompanyOffering,
  CompanyPersonnel,
  EnrichmentResult,
  EntityResolutionCandidate,
  FinancialRecord,
  KnowledgeConflict,
  LegalEntity,
  OnboardingSession,
  OwnershipRecord,
  PastPerformanceRecord,
  SubcontractorRecord,
} from "@/lib/types";
import {
  Badge,
  BidBaseLogo,
  Button,
  LoadingState,
  SurfaceCard,
} from "@/components/ui/Primitives";

const STAGES = [
  { id: 1, title: "Org & Admin" },
  { id: 2, title: "Legal & Enrichment" },
  { id: 3, title: "Addresses & Structure" },
  { id: 4, title: "NAICS & Set-Asides" },
  { id: 5, title: "Financials & Capacity" },
  { id: 6, title: "Offerings & Past Perf" },
  { id: 7, title: "Evidence Vault" },
  { id: 8, title: "ER & Launch" },
];

export function OnboardingWizard() {
  const { user, activeWorkspace, activeWorkspaceId, activeRole } = useAuth();
  const [loading, setLoading] = useState(true);
  const [stage, setStage] = useState(1);
  const [completed, setCompleted] = useState<number[]>([]);
  const [session, setSession] = useState<OnboardingSession | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Stage 2: Legal + Enrichment
  const [legalName, setLegalName] = useState("");
  const [uei, setUei] = useState("");
  const [cage, setCage] = useState("");
  const [enrichment, setEnrichment] = useState<EnrichmentResult | null>(null);

  // Stage 3: Legal entities, addresses, ownership
  const [legalEntities, setLegalEntities] = useState<LegalEntity[]>([]);
  const [leRole, setLeRole] = useState<"parent_company" | "subsidiary" | "joint_venture" | "affiliate">("parent_company");
  const [leName, setLeName] = useState("");
  const [leUei, setLeUei] = useState("");
  const [addresses, setAddresses] = useState<CompanyAddress[]>([]);
  const [addrLine1, setAddrLine1] = useState("");
  const [addrCity, setAddrCity] = useState("");
  const [addrState, setAddrState] = useState("VA");
  const [addrZip, setAddrZip] = useState("");
  const [ownership, setOwnership] = useState<OwnershipRecord[]>([]);
  const [ownerName, setOwnerName] = useState("");
  const [ownerPct, setOwnerPct] = useState("51.00");

  // Stage 4: Classifications
  const [classifications, setClassifications] = useState<CompanyClassification[]>([]);
  const [classType, setClassType] = useState<"NAICS" | "PSC" | "SET_ASIDE">("NAICS");
  const [classCode, setClassCode] = useState("");
  const [classLabel, setClassLabel] = useState("");

  // Stage 5: Financials
  const [financials, setFinancials] = useState<FinancialRecord[]>([]);
  const [finYear, setFinYear] = useState(2025);
  const [finRev, setFinRev] = useState("8500000.00");
  const [finHeadcount, setFinHeadcount] = useState(48);
  const [finAudited, setFinAudited] = useState(true);

  // Stage 6: Offerings, Past Performance, Personnel, Subcontractors
  const [offerings, setOfferings] = useState<CompanyOffering[]>([]);
  const [offName, setOffName] = useState("");
  const [pastPerf, setPastPerf] = useState<PastPerformanceRecord[]>([]);
  const [ppTitle, setPpTitle] = useState("");
  const [ppContract, setPpContract] = useState("");
  const [ppAgency, setPpAgency] = useState("");
  const [ppVal, setPpVal] = useState("1450000.00");
  const [personnel, setPersonnel] = useState<CompanyPersonnel[]>([]);
  const [persName, setPersName] = useState("");
  const [persTitle, setPersTitle] = useState("");
  const [subs, setSubs] = useState<SubcontractorRecord[]>([]);
  const [subName, setSubName] = useState("");
  const [subRole, setSubRole] = useState("");

  // Stage 7: Vault Upload & Extraction Preview
  const [vaultFile, setVaultFile] = useState<File | null>(null);
  const [vaultTitle, setVaultTitle] = useState("");
  const [vaultBusy, setVaultBusy] = useState(false);
  const [extractedPreview, setExtractedPreview] = useState<
    Array<{ node_type: string; external_key: string; label: string; page_number: number; text_span: string }>
  >([]);

  // Stage 8: ER Queue & Conflicts
  const [erQueue, setErQueue] = useState<EntityResolutionCandidate[]>([]);
  const [conflicts, setConflicts] = useState<KnowledgeConflict[]>([]);
  const [rebuilding, setRebuilding] = useState(false);

  const loadAll = useCallback(async () => {
    if (!activeWorkspaceId) return;
    setLoading(true);
    try {
      const [sess, les, addrs, owns, cls, fins, offs, pps, pers, sb, erq, cfs] =
        await Promise.all([
          apiOnboarding.getSession(activeWorkspaceId),
          apiOnboarding.listLegalEntities(activeWorkspaceId),
          apiOnboarding.listAddresses(activeWorkspaceId),
          apiOnboarding.listOwnership(activeWorkspaceId),
          apiOnboarding.listClassifications(activeWorkspaceId),
          apiOnboarding.listFinancials(activeWorkspaceId),
          apiOnboarding.listOfferings(activeWorkspaceId),
          apiOnboarding.listPastPerformance(activeWorkspaceId),
          apiOnboarding.listPersonnel(activeWorkspaceId),
          apiOnboarding.listSubcontractors(activeWorkspaceId),
          apiKg.listResolutionQueue(activeWorkspaceId),
          apiKg.listConflicts(activeWorkspaceId),
        ]);
      setSession(sess);
      setStage(sess.current_stage || 1);
      setCompleted(sess.completed_stages_json || []);
      setLegalEntities(les);
      const primary = les.find((l) => l.entity_role === "company");
      if (primary) {
        setLegalName(primary.legal_name);
        setUei(primary.uei || "");
        setCage(primary.cage_code || "");
      }
      setAddresses(addrs);
      setOwnership(owns);
      setClassifications(cls);
      setFinancials(fins);
      setOfferings(offs);
      setPastPerf(pps);
      setPersonnel(pers);
      setSubs(sb);
      setErQueue(erq);
      setConflicts(cfs);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load onboarding state.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const goToStage = async (nextStage: number, markDone?: number) => {
    if (!activeWorkspaceId) return;
    const nextCompleted = markDone
      ? Array.from(new Set([...completed, markDone]))
      : completed;
    setStage(nextStage);
    setCompleted(nextCompleted);
    setNotice(null);
    setError(null);
    try {
      const updated = await apiOnboarding.updateSession(activeWorkspaceId, {
        current_stage: nextStage,
        completed_stages: nextCompleted,
        status: session?.status === "completed" ? "completed" : "in_progress",
      });
      setSession(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save stage progress.");
    }
  };

  const handleLookupEnrichment = async () => {
    if (!activeWorkspaceId || !legalName.trim()) return;
    setError(null);
    try {
      const res = await apiOnboarding.lookupEnrichment(activeWorkspaceId, {
        legal_name: legalName,
        uei: uei || null,
        cage_code: cage || null,
      });
      setEnrichment(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Enrichment lookup failed.");
    }
  };

  const handleConfirmEnrichment = async (action: "accept" | "edit" | "dismiss") => {
    if (!activeWorkspaceId) return;
    setError(null);
    try {
      await apiOnboarding.confirmEnrichment(activeWorkspaceId, {
        action,
        legal_name: legalName,
        uei: uei || null,
        cage_code: cage || null,
      });
      setEnrichment(null);
      setNotice(action === "dismiss" ? "Enrichment dismissed." : "Legal identity verified and saved.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to confirm enrichment.");
    }
  };

  const handleVaultIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId || !vaultFile) return;
    setVaultBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", vaultFile);
      fd.append("title", vaultTitle || vaultFile.name);
      const res = await apiOnboarding.ingestDocument(activeWorkspaceId, fd);
      setExtractedPreview(res.extracted_entities);
      setVaultFile(null);
      setVaultTitle("");
      setNotice(`Document parsed (${res.page_count} page(s)), encrypted at rest, and ${res.extracted_entities.length} entities extracted.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Document ingestion failed.");
    } finally {
      setVaultBusy(false);
    }
  };

  const handleRebuildAndLaunch = async () => {
    if (!activeWorkspaceId) return;
    setRebuilding(true);
    setError(null);
    try {
      await apiKg.rebuild(activeWorkspaceId);
      await apiOnboarding.updateSession(activeWorkspaceId, {
        current_stage: 8,
        completed_stages: [1, 2, 3, 4, 5, 6, 7, 8],
        status: "completed",
      });
      await loadAll();
      setNotice("Canonical Knowledge Graph rebuilt, entity resolution executed, and workspace launched.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to rebuild Knowledge Graph.");
    } finally {
      setRebuilding(false);
    }
  };

  if (loading) {
    return <LoadingState label="Loading 8-stage Enterprise Onboarding..." />;
  }

  return (
    <div className="min-h-screen bg-canvas text-ink-primary flex flex-col">
      <header className="h-[60px] border-b border-border-default bg-surface px-6 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <BidBaseLogo />
          <div className="h-5 w-px bg-border-default" />
          <span className="text-xs font-semibold text-ink-primary">
            {activeWorkspace?.workspace_name || "Workspace"} · Guided Enterprise Onboarding
          </span>
          <Badge tone={session?.status === "completed" ? "green" : "blue"}>
            Stage {stage} of 8
          </Badge>
        </div>
        <div className="flex items-center gap-2">
          <Link href="/graph">
            <Button variant="outline">
              <Network className="h-3.5 w-3.5" />
              Open Graph
            </Button>
          </Link>
          <Link href="/company">
            <Button variant="primary">
              Company Dashboard
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
        </div>
      </header>

      <div className="max-w-6xl w-full mx-auto px-6 py-6 space-y-6">
        {/* 8-Stage Progress Rail */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
          {STAGES.map((s) => {
            const isActive = stage === s.id;
            const isDone = completed.includes(s.id);
            return (
              <button
                key={s.id}
                type="button"
                data-testid={`onboarding-step-${s.id}`}
                onClick={() => goToStage(s.id)}
                className={`rounded-btn border px-2.5 py-2 text-left transition-colors ${
                  isActive
                    ? "border-ink-primary bg-action-primary text-white"
                    : isDone
                    ? "border-[#BBF7D0] bg-[#F0FDF4] text-[#15803D]"
                    : "border-border-default bg-surface text-ink-secondary hover:border-ink-primary"
                }`}
              >
                <div className="text-[10px] font-bold uppercase tracking-[0.08em]">
                  Step {s.id}
                </div>
                <div className="text-[11px] font-semibold truncate mt-0.5">{s.title}</div>
              </button>
            );
          })}
        </div>

        {notice ? (
          <div className="rounded-btn border border-[#BBF7D0] bg-[#F0FDF4] px-4 py-2.5 text-xs font-medium text-[#15803D]">
            {notice}
          </div>
        ) : null}
        {error ? (
          <div className="rounded-btn border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        {/* Stage 1: Org & Admin */}
        {stage === 1 && (
          <SurfaceCard className="space-y-4">
            <div className="bb-label-uppercase text-ink-muted">Stage 1 · Organization & Administrator</div>
            <h2 className="font-serif text-2xl text-ink-primary">Workspace & Tenant Governance</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
              <div className="rounded-btn border border-border-default bg-canvas p-4">
                <div className="bb-label-uppercase text-ink-muted">Workspace</div>
                <div className="mt-1 font-bold text-ink-primary">{activeWorkspace?.workspace_name}</div>
              </div>
              <div className="rounded-btn border border-border-default bg-canvas p-4">
                <div className="bb-label-uppercase text-ink-muted">Primary Administrator</div>
                <div className="mt-1 font-bold text-ink-primary">{user?.full_name} ({user?.email})</div>
              </div>
              <div className="rounded-btn border border-border-default bg-canvas p-4">
                <div className="bb-label-uppercase text-ink-muted">Assigned RBAC Role</div>
                <div className="mt-1 font-bold text-ink-primary uppercase">{activeRole}</div>
              </div>
            </div>
            <div className="flex justify-end">
              <Button variant="primary" onClick={() => goToStage(2, 1)} data-testid="wizard-next-1">
                Continue to Legal Entity
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </SurfaceCard>
        )}

        {/* Stage 2: Legal Entity & External Enrichment */}
        {stage === 2 && (
          <SurfaceCard className="space-y-4">
            <div className="bb-label-uppercase text-ink-muted">Stage 2 · Legal Entity & External Enrichment</div>
            <h2 className="font-serif text-2xl text-ink-primary">SAM.gov Registration, UEI & CAGE</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
              <div>
                <label className="bb-label-uppercase block text-ink-secondary mb-1">Legal Business Name</label>
                <input
                  data-testid="wiz-legal-name"
                  value={legalName}
                  onChange={(e) => setLegalName(e.target.value)}
                  placeholder="Reva Federal Systems LLC"
                  className="w-full rounded-btn border border-border-default px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="bb-label-uppercase block text-ink-secondary mb-1">12-Char UEI</label>
                <input
                  data-testid="wiz-uei"
                  value={uei}
                  onChange={(e) => setUei(e.target.value.toUpperCase())}
                  placeholder="R7V4G8K2M9P3"
                  className="w-full rounded-btn border border-border-default px-3 py-2 text-xs font-mono"
                />
              </div>
              <div>
                <label className="bb-label-uppercase block text-ink-secondary mb-1">5-Char CAGE / NCAGE</label>
                <input
                  data-testid="wiz-cage"
                  value={cage}
                  onChange={(e) => setCage(e.target.value.toUpperCase())}
                  placeholder="8RFS1"
                  className="w-full rounded-btn border border-border-default px-3 py-2 text-xs font-mono"
                />
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" onClick={handleLookupEnrichment} data-testid="wiz-enrich-btn">
                <Sparkles className="h-3.5 w-3.5" />
                Enrich & Validate Identity
              </Button>
            </div>

            {enrichment ? (
              <SurfaceCard dotted accent="green" className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="bb-label-uppercase text-ink-muted">
                    Source-Attributed Enrichment Confirmation
                  </div>
                  <Badge tone="blue">{enrichment.source}</Badge>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div>
                    <div className="text-ink-muted">Legal Name</div>
                    <div className="font-bold">{enrichment.fields.legal_name}</div>
                  </div>
                  <div>
                    <div className="text-ink-muted">UEI Valid</div>
                    <Badge tone={enrichment.fields.uei_format_valid ? "green" : "red"}>
                      {enrichment.fields.uei_format_valid ? "VALID 12-CHAR" : "INVALID"}
                    </Badge>
                  </div>
                  <div>
                    <div className="text-ink-muted">CAGE Valid</div>
                    <Badge tone={enrichment.fields.cage_format_valid ? "green" : "orange"}>
                      {enrichment.fields.cage_format_valid ? "VALID 5-CHAR" : "CHECK"}
                    </Badge>
                  </div>
                  <div>
                    <div className="text-ink-muted">Retrieved</div>
                    <div className="font-mono text-[11px]">{new Date(enrichment.retrieved_at).toLocaleTimeString()}</div>
                  </div>
                </div>
                <div className="flex gap-2">
                  <Button variant="green" onClick={() => handleConfirmEnrichment("accept")} data-testid="wiz-enrich-accept">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Accept & Verify Identity
                  </Button>
                  <Button variant="outline" onClick={() => handleConfirmEnrichment("dismiss")}>
                    Dismiss
                  </Button>
                </div>
              </SurfaceCard>
            ) : null}

            <div className="flex justify-between pt-2">
              <Button variant="outline" onClick={() => goToStage(1)}>
                <ArrowLeft className="h-3.5 w-3.5" />
                Back
              </Button>
              <Button variant="primary" onClick={() => goToStage(3, 2)} data-testid="wizard-next-2">
                Continue to Structure
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </SurfaceCard>
        )}

        {/* Stage 3: Addresses, Ownership & Corporate Structure */}
        {stage === 3 && (
          <SurfaceCard className="space-y-5">
            <div className="bb-label-uppercase text-ink-muted">Stage 3 · Corporate Structure, Addresses & Ownership</div>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
              <div className="rounded-btn border border-border-default p-3 space-y-2">
                <div className="font-bold">Parent / Subsidiary / JV Entities ({legalEntities.filter((e) => e.entity_role !== "company").length})</div>
                <select value={leRole} onChange={(e) => setLeRole(e.target.value as typeof leRole)} className="w-full rounded-btn border border-border-default bg-surface px-2 py-1.5">
                  <option value="parent_company">Parent Company</option>
                  <option value="subsidiary">Subsidiary</option>
                  <option value="joint_venture">Joint Venture</option>
                  <option value="affiliate">Affiliate</option>
                </select>
                <input value={leName} onChange={(e) => setLeName(e.target.value)} placeholder="Entity Legal Name" className="w-full rounded-btn border border-border-default px-2.5 py-1.5" />
                <input value={leUei} onChange={(e) => setLeUei(e.target.value)} placeholder="UEI (optional)" className="w-full rounded-btn border border-border-default px-2.5 py-1.5" />
                <Button
                  variant="outline"
                  onClick={async () => {
                    if (!activeWorkspaceId || !leName.trim()) return;
                    await apiOnboarding.createLegalEntity(activeWorkspaceId, { entity_role: leRole, legal_name: leName, uei: leUei || null });
                    setLeName("");
                    setLeUei("");
                    await loadAll();
                  }}
                >
                  Add Related Entity
                </Button>
                <div className="space-y-1 pt-1">
                  {legalEntities.map((le) => (
                    <div key={le.id} className="flex items-center justify-between border-b border-border-subtle py-1">
                      <span>{le.legal_name} ({le.entity_role})</span>
                      {le.entity_role !== "company" && (
                        <button type="button" onClick={async () => { if (activeWorkspaceId) { await apiOnboarding.archiveLegalEntity(activeWorkspaceId, le.id, "Removed in onboarding"); await loadAll(); } }} className="text-ink-muted hover:text-[#B91C1C]">
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-btn border border-border-default p-3 space-y-2">
                <div className="font-bold">Business Addresses ({addresses.length})</div>
                <input value={addrLine1} onChange={(e) => setAddrLine1(e.target.value)} placeholder="Street Line 1" className="w-full rounded-btn border border-border-default px-2.5 py-1.5" />
                <div className="grid grid-cols-3 gap-1.5">
                  <input value={addrCity} onChange={(e) => setAddrCity(e.target.value)} placeholder="City" className="rounded-btn border border-border-default px-2 py-1.5" />
                  <input value={addrState} onChange={(e) => setAddrState(e.target.value)} placeholder="State" className="rounded-btn border border-border-default px-2 py-1.5" />
                  <input value={addrZip} onChange={(e) => setAddrZip(e.target.value)} placeholder="ZIP" className="rounded-btn border border-border-default px-2 py-1.5" />
                </div>
                <Button
                  variant="outline"
                  onClick={async () => {
                    if (!activeWorkspaceId || !addrLine1.trim()) return;
                    await apiOnboarding.createAddress(activeWorkspaceId, { address_type: "headquarters", line1: addrLine1, city: addrCity, state: addrState, postal_code: addrZip, is_primary: true });
                    setAddrLine1("");
                    setAddrCity("");
                    setAddrZip("");
                    await loadAll();
                  }}
                >
                  Add Address
                </Button>
                <div className="space-y-1 pt-1">
                  {addresses.map((a) => (
                    <div key={a.id} className="flex items-center justify-between border-b border-border-subtle py-1">
                      <span>{a.line1}, {a.city}, {a.state}</span>
                      <button type="button" onClick={async () => { if (activeWorkspaceId) { await apiOnboarding.archiveAddress(activeWorkspaceId, a.id, "Removed in onboarding"); await loadAll(); } }} className="text-ink-muted hover:text-[#B91C1C]">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-btn border border-border-default p-3 space-y-2">
                <div className="font-bold">Ownership Structure ({ownership.length})</div>
                <input value={ownerName} onChange={(e) => setOwnerName(e.target.value)} placeholder="Beneficial Owner Name" className="w-full rounded-btn border border-border-default px-2.5 py-1.5" />
                <input value={ownerPct} onChange={(e) => setOwnerPct(e.target.value)} placeholder="Equity %" className="w-full rounded-btn border border-border-default px-2.5 py-1.5" />
                <Button
                  variant="outline"
                  onClick={async () => {
                    if (!activeWorkspaceId || !ownerName.trim()) return;
                    await apiOnboarding.createOwnership(activeWorkspaceId, { owner_name: ownerName, owner_type: "individual", ownership_pct: ownerPct, is_controlling: Number(ownerPct) >= 50 });
                    setOwnerName("");
                    await loadAll();
                  }}
                >
                  Add Owner
                </Button>
                <div className="space-y-1 pt-1">
                  {ownership.map((o) => (
                    <div key={o.id} className="flex items-center justify-between border-b border-border-subtle py-1">
                      <span>{o.owner_name} ({o.ownership_pct}%)</span>
                      <button type="button" onClick={async () => { if (activeWorkspaceId) { await apiOnboarding.archiveOwnership(activeWorkspaceId, o.id, "Removed in onboarding"); await loadAll(); } }} className="text-ink-muted hover:text-[#B91C1C]">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="flex justify-between">
              <Button variant="outline" onClick={() => goToStage(2)}><ArrowLeft className="h-3.5 w-3.5" />Back</Button>
              <Button variant="primary" onClick={() => goToStage(4, 3)} data-testid="wizard-next-3">Continue to Classifications<ArrowRight className="h-3.5 w-3.5" /></Button>
            </div>
          </SurfaceCard>
        )}

        {/* Stage 4: NAICS, PSC & Set-Asides */}
        {stage === 4 && (
          <SurfaceCard className="space-y-4">
            <div className="bb-label-uppercase text-ink-muted">Stage 4 · NAICS, PSC & Socioeconomic Set-Asides</div>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-2 text-xs">
              <select value={classType} onChange={(e) => setClassType(e.target.value as typeof classType)} className="rounded-btn border border-border-default bg-surface px-2.5 py-2">
                <option value="NAICS">NAICS</option>
                <option value="PSC">PSC</option>
                <option value="SET_ASIDE">Set-Aside</option>
              </select>
              <input value={classCode} onChange={(e) => setClassCode(e.target.value)} placeholder="541512 / D310 / SBA" className="rounded-btn border border-border-default px-3 py-2" />
              <input value={classLabel} onChange={(e) => setClassLabel(e.target.value)} placeholder="Description / Authority" className="rounded-btn border border-border-default px-3 py-2" />
              <Button
                variant="outline"
                onClick={async () => {
                  if (!activeWorkspaceId || !classCode.trim()) return;
                  await apiOnboarding.createClassification(activeWorkspaceId, { classification_type: classType, code: classCode.trim(), label: classLabel.trim() || classCode.trim(), is_primary: classifications.length === 0 });
                  setClassCode("");
                  setClassLabel("");
                  await loadAll();
                }}
              >
                Add Classification
              </Button>
            </div>
            <div className="flex flex-wrap gap-2">
              {classifications.map((c) => (
                <Badge key={c.id} tone={c.classification_type === "NAICS" ? "blue" : c.classification_type === "PSC" ? "purple" : "green"}>
                  {c.classification_type}: {c.code} ({c.label})
                </Badge>
              ))}
            </div>
            <div className="flex justify-between">
              <Button variant="outline" onClick={() => goToStage(3)}><ArrowLeft className="h-3.5 w-3.5" />Back</Button>
              <Button variant="primary" onClick={() => goToStage(5, 4)} data-testid="wizard-next-4">Continue to Financials<ArrowRight className="h-3.5 w-3.5" /></Button>
            </div>
          </SurfaceCard>
        )}

        {/* Stage 5: Multi-Year Decimal Financials */}
        {stage === 5 && (
          <SurfaceCard className="space-y-4">
            <div className="bb-label-uppercase text-ink-muted">Stage 5 · Multi-Year Financials & Delivery Capacity</div>
            <div className="grid grid-cols-1 md:grid-cols-5 gap-2 text-xs">
              <input type="number" value={finYear} onChange={(e) => setFinYear(Number(e.target.value))} placeholder="Fiscal Year" className="rounded-btn border border-border-default px-3 py-2" />
              <input value={finRev} onChange={(e) => setFinRev(e.target.value)} placeholder="Annual Revenue USD" className="rounded-btn border border-border-default px-3 py-2 tabular-nums-currency" />
              <input type="number" value={finHeadcount} onChange={(e) => setFinHeadcount(Number(e.target.value))} placeholder="Headcount" className="rounded-btn border border-border-default px-3 py-2" />
              <label className="flex items-center gap-2 px-2">
                <input type="checkbox" checked={finAudited} onChange={(e) => setFinAudited(e.target.checked)} />
                <span>Audited</span>
              </label>
              <Button
                variant="outline"
                onClick={async () => {
                  if (!activeWorkspaceId) return;
                  await apiOnboarding.createFinancial(activeWorkspaceId, { fiscal_year: finYear, annual_revenue_usd: finRev, employee_headcount: finHeadcount, is_audited: finAudited });
                  await loadAll();
                }}
              >
                Add Fiscal Year
              </Button>
            </div>
            <div className="space-y-1.5 text-xs">
              {financials.map((f) => (
                <div key={f.id} className="flex items-center justify-between border-b border-border-subtle py-1.5">
                  <span className="font-semibold">FY{f.fiscal_year} · ${f.annual_revenue_usd} · {f.employee_headcount} staff</span>
                  <Badge tone={f.is_audited ? "green" : "neutral"}>{f.is_audited ? "Audited" : "Unaudited"}</Badge>
                </div>
              ))}
            </div>
            <div className="flex justify-between">
              <Button variant="outline" onClick={() => goToStage(4)}><ArrowLeft className="h-3.5 w-3.5" />Back</Button>
              <Button variant="primary" onClick={() => goToStage(6, 5)} data-testid="wizard-next-5">Continue to Offerings & Past Perf<ArrowRight className="h-3.5 w-3.5" /></Button>
            </div>
          </SurfaceCard>
        )}

        {/* Stage 6: Offerings, Past Performance, Personnel & Subcontractors */}
        {stage === 6 && (
          <SurfaceCard className="space-y-4">
            <div className="bb-label-uppercase text-ink-muted">Stage 6 · Offerings, Past Performance, Key Personnel & Partners</div>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
              <div className="rounded-btn border border-border-default p-3 space-y-2">
                <div className="font-bold">Past Performance & Contracts ({pastPerf.length})</div>
                <input value={ppTitle} onChange={(e) => setPpTitle(e.target.value)} placeholder="Project Title" className="w-full rounded-btn border border-border-default px-2.5 py-1.5" />
                <div className="grid grid-cols-3 gap-1.5">
                  <input value={ppContract} onChange={(e) => setPpContract(e.target.value)} placeholder="Contract #" className="rounded-btn border border-border-default px-2 py-1.5" />
                  <input value={ppAgency} onChange={(e) => setPpAgency(e.target.value)} placeholder="Agency" className="rounded-btn border border-border-default px-2 py-1.5" />
                  <input value={ppVal} onChange={(e) => setPpVal(e.target.value)} placeholder="Value USD" className="rounded-btn border border-border-default px-2 py-1.5" />
                </div>
                <Button
                  variant="outline"
                  onClick={async () => {
                    if (!activeWorkspaceId || !ppTitle.trim() || !ppContract.trim()) return;
                    await apiOnboarding.createPastPerformance(activeWorkspaceId, { project_title: ppTitle, contract_number: ppContract, agency_name: ppAgency || "Federal Agency", contract_value_usd: ppVal });
                    setPpTitle("");
                    setPpContract("");
                    await loadAll();
                  }}
                >
                  Add Past Performance
                </Button>
                {pastPerf.map((p) => (
                  <div key={p.id} className="border-b border-border-subtle py-1">{p.contract_number} · {p.project_title} (${p.contract_value_usd})</div>
                ))}
              </div>

              <div className="rounded-btn border border-border-default p-3 space-y-2">
                <div className="font-bold">Offerings ({offerings.length}), Personnel ({personnel.length}) & Teaming ({subs.length})</div>
                <div className="flex gap-1.5">
                  <input value={offName} onChange={(e) => setOffName(e.target.value)} placeholder="Offering / Service Name" className="flex-1 rounded-btn border border-border-default px-2.5 py-1.5" />
                  <Button variant="outline" onClick={async () => { if (!activeWorkspaceId || !offName.trim()) return; await apiOnboarding.createOffering(activeWorkspaceId, { name: offName, offering_type: "service" }); setOffName(""); await loadAll(); }}>Add</Button>
                </div>
                <div className="flex gap-1.5">
                  <input value={persName} onChange={(e) => setPersName(e.target.value)} placeholder="Key Personnel Name" className="flex-1 rounded-btn border border-border-default px-2.5 py-1.5" />
                  <input value={persTitle} onChange={(e) => setPersTitle(e.target.value)} placeholder="Title" className="w-32 rounded-btn border border-border-default px-2 py-1.5" />
                  <Button variant="outline" onClick={async () => { if (!activeWorkspaceId || !persName.trim()) return; await apiOnboarding.createPersonnel(activeWorkspaceId, { full_name: persName, title: persTitle || "Lead" }); setPersName(""); setPersTitle(""); await loadAll(); }}>Add</Button>
                </div>
                <div className="flex gap-1.5">
                  <input value={subName} onChange={(e) => setSubName(e.target.value)} placeholder="Subcontractor Legal Name" className="flex-1 rounded-btn border border-border-default px-2.5 py-1.5" />
                  <input value={subRole} onChange={(e) => setSubRole(e.target.value)} placeholder="Role" className="w-32 rounded-btn border border-border-default px-2 py-1.5" />
                  <Button variant="outline" onClick={async () => { if (!activeWorkspaceId || !subName.trim()) return; await apiOnboarding.createSubcontractor(activeWorkspaceId, { legal_name: subName, capability_role: subRole || "Teaming" }); setSubName(""); setSubRole(""); await loadAll(); }}>Add</Button>
                </div>
              </div>
            </div>
            <div className="flex justify-between">
              <Button variant="outline" onClick={() => goToStage(5)}><ArrowLeft className="h-3.5 w-3.5" />Back</Button>
              <Button variant="primary" onClick={() => goToStage(7, 6)} data-testid="wizard-next-6">Continue to Evidence Vault<ArrowRight className="h-3.5 w-3.5" /></Button>
            </div>
          </SurfaceCard>
        )}

        {/* Stage 7: Intelligent Evidence Vault */}
        {stage === 7 && (
          <SurfaceCard className="space-y-4">
            <div className="bb-label-uppercase text-ink-muted">Stage 7 · Intelligent Evidence Vault (Encrypted + Page Provenance)</div>
            <form onSubmit={handleVaultIngest} className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs items-end">
              <div>
                <label className="bb-label-uppercase block text-ink-secondary mb-1">Document Title</label>
                <input value={vaultTitle} onChange={(e) => setVaultTitle(e.target.value)} placeholder="ISO 27001 / Past Perf Dossier" className="w-full rounded-btn border border-border-default px-3 py-2" />
              </div>
              <div className="md:col-span-2">
                <label className="bb-label-uppercase block text-ink-secondary mb-1">Select PDF / DOCX / XLSX / Scanned Image</label>
                <input type="file" data-testid="wiz-vault-file" onChange={(e) => setVaultFile(e.target.files?.[0] || null)} className="w-full text-xs" />
              </div>
              <Button type="submit" variant="green" disabled={vaultBusy || !vaultFile} data-testid="wiz-vault-upload-btn">
                <UploadCloud className="h-3.5 w-3.5" />
                {vaultBusy ? "Parsing..." : "Upload & Extract"}
              </Button>
            </form>

            {extractedPreview.length > 0 && (
              <div className="rounded-btn border border-border-default bg-canvas p-3 space-y-2">
                <div className="bb-label-uppercase text-ink-muted">Extracted Ontology Entities & Page Provenance</div>
                <div className="space-y-1.5 max-h-56 overflow-y-auto text-xs">
                  {extractedPreview.map((ent, idx) => (
                    <div key={`${ent.external_key}-${idx}`} className="rounded-btn border border-border-subtle bg-surface p-2 flex items-start justify-between gap-3">
                      <div>
                        <Badge tone="blue">{ent.node_type}</Badge>{" "}
                        <span className="font-semibold text-ink-primary">{ent.label}</span>
                        <div className="text-[11px] text-ink-muted mt-1">&ldquo;{ent.text_span}&rdquo;</div>
                      </div>
                      <Badge tone="neutral">Page {ent.page_number}</Badge>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="flex justify-between">
              <Button variant="outline" onClick={() => goToStage(6)}><ArrowLeft className="h-3.5 w-3.5" />Back</Button>
              <Button variant="primary" onClick={() => goToStage(8, 7)} data-testid="wizard-next-7">Continue to ER & Launch<ArrowRight className="h-3.5 w-3.5" /></Button>
            </div>
          </SurfaceCard>
        )}

        {/* Stage 8: Entity Resolution, Conflict Review & Launch */}
        {stage === 8 && (
          <SurfaceCard className="space-y-4">
            <div className="bb-label-uppercase text-ink-muted">Stage 8 · Entity Resolution, Conflict Check & Launch</div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="rounded-btn border border-border-default p-3">
                <div className="font-bold">Pending Entity Resolution Pairs: {erQueue.length}</div>
                <p className="text-ink-muted mt-1">Borderline matches (0.50–0.85) can be merged, kept separate, or linked as parent/subsidiary in the Company Dashboard.</p>
              </div>
              <div className="rounded-btn border border-border-default p-3">
                <div className="font-bold">Open Cross-Document Conflicts: {conflicts.length}</div>
                <p className="text-ink-muted mt-1">Contradictory turnover or registration values are preserved alongside source provenance for review.</p>
              </div>
            </div>
            <div className="flex justify-between">
              <Button variant="outline" onClick={() => goToStage(7)}><ArrowLeft className="h-3.5 w-3.5" />Back</Button>
              <Button variant="green" onClick={handleRebuildAndLaunch} disabled={rebuilding} data-testid="wiz-launch-btn">
                <ShieldCheck className="h-3.5 w-3.5" />
                {rebuilding ? "Rebuilding Graph..." : "Rebuild Canonical KG & Complete Onboarding"}
              </Button>
            </div>
          </SurfaceCard>
        )}
      </div>
    </div>
  );
}
