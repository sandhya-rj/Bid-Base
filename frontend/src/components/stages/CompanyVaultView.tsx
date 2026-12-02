"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Maximize2, Sparkles } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiAudit, apiAuth, apiCompany, apiKg, apiOnboarding } from "@/lib/api";
import type {
  AuditRecord,
  Capability,
  Certification,
  CompanyAddress,
  CompanyClassification,
  CompanyOffering,
  CompanyPersonnel,
  ComplianceRuleConfig,
  EnterpriseReadiness,
  EntityResolutionCandidate,
  EvidenceDocument,
  FinancialRecord,
  GraphQualityMetrics,
  KnowledgeConflict,
  LegalEntity,
  OwnershipRecord,
  PastPerformanceRecord,
  SubcontractorRecord,
  WorkspaceMembership,
} from "@/lib/types";
import { Button, LoadingState, SectionHeader } from "@/components/ui/Primitives";
import { ReadinessOverviewTab } from "@/components/company/ReadinessOverviewTab";
import { CorporateStructureTab } from "@/components/company/CorporateStructureTab";
import {
  CapabilitiesOfferingsTab,
  CertificationsManagerTab,
  EvidenceVaultTab,
} from "@/components/company/CapabilitiesVaultTabs";
import {
  ComplianceRbacAuditTab,
  EntityResolutionConflictsTab,
} from "@/components/company/GovernanceQueuesTab";

type CompanyTab =
  | "overview"
  | "structure"
  | "capabilities"
  | "vault"
  | "certifications"
  | "resolution"
  | "governance";

const TABS: Array<{ id: CompanyTab; label: string }> = [
  { id: "overview", label: "1. Overview & Readiness" },
  { id: "structure", label: "2. Profile & Structure" },
  { id: "capabilities", label: "3. Capabilities & Past Perf" },
  { id: "vault", label: "4. Evidence Vault" },
  { id: "certifications", label: "5. Certifications" },
  { id: "resolution", label: "6. ER & Conflicts" },
  { id: "governance", label: "7. Rules, RBAC & Audit" },
];

export function CompanyVaultView() {
  const { activeWorkspaceId, activeRole } = useAuth();
  const [activeTab, setActiveTab] = useState<CompanyTab>("overview");
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Profile form state (preserves Stage 1 testids)
  const [legalName, setLegalName] = useState("");
  const [uei, setUei] = useState("");
  const [cageCode, setCageCode] = useState("");
  const [samRegistered, setSamRegistered] = useState(true);
  const [samExpiry, setSamExpiry] = useState("");
  const [turnover, setTurnover] = useState("5000000.00");
  const [naicsStr, setNaicsStr] = useState("541512, 541519");
  const [pscStr, setPscStr] = useState("D310");
  const [setAsidesStr, setSetAsidesStr] = useState("SBA");
  const [servicesStr, setServicesStr] = useState("Cloud Zero Trust, Cybersecurity");
  const [geographiesStr, setGeographiesStr] = useState("VA, MD, DC");
  const [summary, setSummary] = useState("");

  // Enterprise datasets
  const [readiness, setReadiness] = useState<EnterpriseReadiness | null>(null);
  const [quality, setQuality] = useState<GraphQualityMetrics | null>(null);
  const [docs, setDocs] = useState<EvidenceDocument[]>([]);
  const [certs, setCerts] = useState<Certification[]>([]);
  const [caps, setCaps] = useState<Capability[]>([]);
  const [members, setMembers] = useState<WorkspaceMembership[]>([]);
  const [legalEntities, setLegalEntities] = useState<LegalEntity[]>([]);
  const [addresses, setAddresses] = useState<CompanyAddress[]>([]);
  const [ownership, setOwnership] = useState<OwnershipRecord[]>([]);
  const [classifications, setClassifications] = useState<CompanyClassification[]>([]);
  const [financials, setFinancials] = useState<FinancialRecord[]>([]);
  const [offerings, setOfferings] = useState<CompanyOffering[]>([]);
  const [personnel, setPersonnel] = useState<CompanyPersonnel[]>([]);
  const [pastPerf, setPastPerf] = useState<PastPerformanceRecord[]>([]);
  const [subs, setSubs] = useState<SubcontractorRecord[]>([]);
  const [erQueue, setErQueue] = useState<EntityResolutionCandidate[]>([]);
  const [conflicts, setConflicts] = useState<KnowledgeConflict[]>([]);
  const [rules, setRules] = useState<ComplianceRuleConfig[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditRecord[]>([]);

  const loadAll = useCallback(async () => {
    if (!activeWorkspaceId) return;
    setLoading(true);
    setError(null);
    try {
      const [
        profRes,
        rdRes,
        qualRes,
        docsRes,
        certsRes,
        capsRes,
        memRes,
        leRes,
        addrRes,
        ownRes,
        clsRes,
        finRes,
        offRes,
        persRes,
        ppRes,
        subRes,
        erRes,
        confRes,
        rulesRes,
        auditRes,
      ] = await Promise.allSettled([
        apiCompany.getProfile(activeWorkspaceId),
        apiOnboarding.getReadiness(activeWorkspaceId),
        apiKg.getQuality(activeWorkspaceId),
        apiCompany.listDocuments(activeWorkspaceId),
        apiCompany.listCertifications(activeWorkspaceId),
        apiCompany.listCapabilities(activeWorkspaceId),
        apiAuth.listMembers(activeWorkspaceId),
        apiOnboarding.listLegalEntities(activeWorkspaceId),
        apiOnboarding.listAddresses(activeWorkspaceId),
        apiOnboarding.listOwnership(activeWorkspaceId),
        apiOnboarding.listClassifications(activeWorkspaceId),
        apiOnboarding.listFinancials(activeWorkspaceId),
        apiOnboarding.listOfferings(activeWorkspaceId),
        apiOnboarding.listPersonnel(activeWorkspaceId),
        apiOnboarding.listPastPerformance(activeWorkspaceId),
        apiOnboarding.listSubcontractors(activeWorkspaceId),
        apiKg.listResolutionQueue(activeWorkspaceId),
        apiKg.listConflicts(activeWorkspaceId),
        apiOnboarding.listComplianceRules(activeWorkspaceId),
        apiAudit.list(activeWorkspaceId),
      ]);

      if (profRes.status === "fulfilled") {
        const p = profRes.value;
        setLegalName(p.legal_name);
        setUei(p.uei || "");
        setCageCode(p.cage_code || "");
        setSamRegistered(p.sam_registered);
        setSamExpiry(p.sam_expiry_date || "");
        setTurnover(p.annual_turnover_usd);
        setNaicsStr(p.naics_codes.join(", "));
        setPscStr(p.psc_codes.join(", "));
        setSetAsidesStr(p.set_aside_eligibilities.join(", "));
        setServicesStr(p.services.join(", "));
        setGeographiesStr(p.geographies.join(", "));
        setSummary(p.capabilities_summary);
      }
      if (rdRes.status === "fulfilled") setReadiness(rdRes.value);
      if (qualRes.status === "fulfilled") setQuality(qualRes.value);
      if (docsRes.status === "fulfilled") setDocs(docsRes.value);
      if (certsRes.status === "fulfilled") setCerts(certsRes.value);
      if (capsRes.status === "fulfilled") setCaps(capsRes.value);
      if (memRes.status === "fulfilled") setMembers(memRes.value);
      if (leRes.status === "fulfilled") setLegalEntities(leRes.value);
      if (addrRes.status === "fulfilled") setAddresses(addrRes.value);
      if (ownRes.status === "fulfilled") setOwnership(ownRes.value);
      if (clsRes.status === "fulfilled") setClassifications(clsRes.value);
      if (finRes.status === "fulfilled") setFinancials(finRes.value);
      if (offRes.status === "fulfilled") setOfferings(offRes.value);
      if (persRes.status === "fulfilled") setPersonnel(persRes.value);
      if (ppRes.status === "fulfilled") setPastPerf(ppRes.value);
      if (subRes.status === "fulfilled") setSubs(subRes.value);
      if (erRes.status === "fulfilled") setErQueue(erRes.value);
      if (confRes.status === "fulfilled") setConflicts(confRes.value);
      if (rulesRes.status === "fulfilled") setRules(rulesRes.value);
      if (auditRes.status === "fulfilled") setAuditLogs(auditRes.value);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load company intelligence.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const splitCsv = (s: string) =>
    s.split(",").map((x) => x.trim()).filter(Boolean);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId) return;
    setError(null);
    setMsg(null);
    try {
      await apiCompany.upsertProfile(activeWorkspaceId, {
        legal_name: legalName.trim(),
        uei: uei.trim() || null,
        cage_code: cageCode.trim() || null,
        sam_registered: samRegistered,
        sam_expiry_date: samExpiry || null,
        annual_turnover_usd: turnover.trim() || "0.00",
        naics_codes: splitCsv(naicsStr),
        psc_codes: splitCsv(pscStr),
        set_aside_eligibilities: splitCsv(setAsidesStr),
        services: splitCsv(servicesStr),
        capabilities_summary: summary.trim(),
        geographies: splitCsv(geographiesStr),
        exclusion_flags: [],
      });
      await apiKg.rebuild(activeWorkspaceId);
      setMsg("Company profile saved and canonical Knowledge Graph synchronized.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save profile.");
    }
  };

  if (loading) {
    return <LoadingState label="Loading Company Intelligence Dashboard..." />;
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Organization · Company Intelligence Dashboard"
        title="Enterprise Readiness, Vault & Knowledge Graph"
        description="Full lifecycle management for corporate identity, encrypted evidence, certifications, entity resolution, and deterministic compliance."
        actions={
          <div className="flex items-center gap-2">
            <Link href="/onboarding">
              <Button variant="outline">
                <Sparkles className="h-3.5 w-3.5" />
                8-Stage Wizard
              </Button>
            </Link>
            <Link href="/graph" data-testid="open-graph-alone-btn">
              <Button variant="primary">
                <Maximize2 className="h-3.5 w-3.5" />
                Open Graph Alone
              </Button>
            </Link>
          </div>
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

      {/* 7-Tab Navigation Bar */}
      <div className="flex flex-wrap gap-1.5 border-b border-border-default pb-3">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            data-testid={`company-tab-${t.id}`}
            onClick={() => setActiveTab(t.id)}
            className={`px-3 py-1.5 rounded-btn text-[11px] font-bold uppercase tracking-[0.06em] border transition-colors ${
              activeTab === t.id
                ? "bg-action-primary text-white border-action-primary"
                : "bg-surface text-ink-secondary border-border-default hover:border-ink-primary"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeTab === "overview" && (
        <ReadinessOverviewTab
          readiness={readiness}
          quality={quality}
          onOpenConflictsTab={() => setActiveTab("resolution")}
        />
      )}

      {activeTab === "structure" && activeWorkspaceId && (
        <CorporateStructureTab
          wsId={activeWorkspaceId}
          legalName={legalName}
          setLegalName={setLegalName}
          uei={uei}
          setUei={setUei}
          cageCode={cageCode}
          setCageCode={setCageCode}
          samRegistered={samRegistered}
          setSamRegistered={setSamRegistered}
          samExpiry={samExpiry}
          setSamExpiry={setSamExpiry}
          turnover={turnover}
          setTurnover={setTurnover}
          naicsStr={naicsStr}
          setNaicsStr={setNaicsStr}
          pscStr={pscStr}
          setPscStr={setPscStr}
          setAsidesStr={setAsidesStr}
          setSetAsidesStr={setSetAsidesStr}
          servicesStr={servicesStr}
          setServicesStr={setServicesStr}
          geographiesStr={geographiesStr}
          setGeographiesStr={setGeographiesStr}
          summary={summary}
          setSummary={setSummary}
          onSaveProfile={handleSaveProfile}
          legalEntities={legalEntities}
          addresses={addresses}
          ownership={ownership}
          classifications={classifications}
          financials={financials}
          onReload={loadAll}
        />
      )}

      {activeTab === "capabilities" && activeWorkspaceId && (
        <CapabilitiesOfferingsTab
          wsId={activeWorkspaceId}
          caps={caps}
          offerings={offerings}
          pastPerf={pastPerf}
          personnel={personnel}
          subs={subs}
          docs={docs}
          onReload={loadAll}
        />
      )}

      {activeTab === "vault" && activeWorkspaceId && (
        <EvidenceVaultTab wsId={activeWorkspaceId} docs={docs} onReload={loadAll} />
      )}

      {activeTab === "certifications" && activeWorkspaceId && (
        <CertificationsManagerTab
          wsId={activeWorkspaceId}
          certs={certs}
          docs={docs}
          onReload={loadAll}
        />
      )}

      {activeTab === "resolution" && activeWorkspaceId && (
        <EntityResolutionConflictsTab
          wsId={activeWorkspaceId}
          erQueue={erQueue}
          conflicts={conflicts}
          onReload={loadAll}
        />
      )}

      {activeTab === "governance" && activeWorkspaceId && (
        <ComplianceRbacAuditTab
          wsId={activeWorkspaceId}
          activeRole={activeRole}
          members={members}
          rules={rules}
          auditLogs={auditLogs}
          onReload={loadAll}
        />
      )}
    </div>
  );
}
