"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Maximize2, UploadCloud } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiAuth, apiCompany } from "@/lib/api";
import type {
  Capability,
  Certification,
  CompanyReadiness,
  EvidenceDocument,
  KnowledgeGraph,
  Role,
  WorkspaceMembership,
} from "@/lib/types";
import {
  Badge,
  Button,
  KpiTile,
  LoadingState,
  SectionHeader,
  SurfaceCard,
} from "@/components/ui/Primitives";

export function CompanyVaultView() {
  const { activeWorkspaceId, activeRole } = useAuth();
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Profile form state
  const [legalName, setLegalName] = useState("");
  const [uei, setUei] = useState("");
  const [cageCode, setCageCode] = useState("");
  const [samRegistered, setSamRegistered] = useState(true);
  const [samExpiry, setSamExpiry] = useState("2028-12-31");
  const [turnover, setTurnover] = useState("3500000.00");
  const [naicsStr, setNaicsStr] = useState("541511, 541512");
  const [pscStr, setPscStr] = useState("D302");
  const [setAsidesStr, setSetAsidesStr] = useState("SBA");
  const [servicesStr, setServicesStr] = useState("Cloud Migration, Zero Trust DevSecOps");
  const [summary, setSummary] = useState("");
  const [geographiesStr, setGeographiesStr] = useState("VA, MD, DC");

  // Vault, Readiness, Graph, Members
  const [docs, setDocs] = useState<EvidenceDocument[]>([]);
  const [certs, setCerts] = useState<Certification[]>([]);
  const [caps, setCaps] = useState<Capability[]>([]);
  const [readiness, setReadiness] = useState<CompanyReadiness | null>(null);
  const [graph, setGraph] = useState<KnowledgeGraph | null>(null);
  const [members, setMembers] = useState<WorkspaceMembership[]>([]);

  // Upload form
  const [docType, setDocType] = useState("past_performance");
  const [docTitle, setDocTitle] = useState("");
  const [docExpiry, setDocExpiry] = useState("");
  const [docFile, setDocFile] = useState<File | null>(null);

  // Cert & Cap quick add
  const [certName, setCertName] = useState("");
  const [certCode, setCertCode] = useState("");
  const [certDocId, setCertDocId] = useState("");
  const [capName, setCapName] = useState("");
  const [capDesc, setCapDesc] = useState("");
  const [capValue, setCapValue] = useState("750000.00");
  const [capDocId, setCapDocId] = useState("");

  // Team member invite
  const [invEmail, setInvEmail] = useState("");
  const [invName, setInvName] = useState("");
  const [invPass, setInvPass] = useState("");
  const [invRole, setInvRole] = useState<Role>("proposal_lead");

  const splitCsv = (s: string) =>
    s
      .split(",")
      .map((x) => x.trim())
      .filter(Boolean);

  const loadAll = useCallback(async () => {
    if (!activeWorkspaceId) return;
    setLoading(true);
    try {
      const mems = await apiAuth.listMembers(activeWorkspaceId);
      setMembers(mems);
      try {
        const p = await apiCompany.getProfile(activeWorkspaceId);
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
        setSummary(p.capabilities_summary);
        setGeographiesStr(p.geographies.join(", "));

        const [d, ce, ca, r, g] = await Promise.all([
          apiCompany.listDocuments(activeWorkspaceId),
          apiCompany.listCertifications(activeWorkspaceId),
          apiCompany.listCapabilities(activeWorkspaceId),
          apiCompany.getReadiness(activeWorkspaceId),
          apiCompany.getGraph(activeWorkspaceId),
        ]);
        setDocs(d);
        setCerts(ce);
        setCaps(ca);
        setReadiness(r);
        setGraph(g);
      } catch (err) {
        if (!(err instanceof ApiError && err.status === 404)) {
          throw err;
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load company vault");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId) return;
    setError(null);
    setMsg(null);
    try {
      await apiCompany.upsertProfile(activeWorkspaceId, {
        legal_name: legalName,
        uei: uei || null,
        cage_code: cageCode || null,
        sam_registered: samRegistered,
        sam_expiry_date: samExpiry || null,
        annual_turnover_usd: turnover || "0.00",
        naics_codes: splitCsv(naicsStr),
        psc_codes: splitCsv(pscStr),
        set_aside_eligibilities: splitCsv(setAsidesStr),
        services: splitCsv(servicesStr),
        capabilities_summary: summary,
        geographies: splitCsv(geographiesStr),
        exclusion_flags: [],
      });
      setMsg("Company profile saved, PRISM facts updated, and Knowledge Graph synced.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save profile");
    }
  };

  const handleUploadDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId || !docFile) return;
    setError(null);
    setMsg(null);
    try {
      const fd = new FormData();
      fd.append("file", docFile);
      fd.append("doc_type", docType);
      fd.append("title", docTitle || docFile.name);
      if (docExpiry) fd.append("expiry_date", docExpiry);
      await apiCompany.uploadDocument(activeWorkspaceId, fd);
      setDocTitle("");
      setDocExpiry("");
      setDocFile(null);
      setMsg("Evidence document extracted, hashed (SHA-256), and linked to Knowledge Graph.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed");
    }
  };

  const handleAddCert = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId || !certName) return;
    setError(null);
    try {
      await apiCompany.createCertification(activeWorkspaceId, {
        cert_name: certName,
        cert_code: certCode || null,
        evidence_document_id: certDocId || null,
      });
      setCertName("");
      setCertCode("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add certification");
    }
  };

  const handleAddCap = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId || !capName) return;
    setError(null);
    try {
      await apiCompany.createCapability(activeWorkspaceId, {
        name: capName,
        category: "past_performance",
        description: capDesc,
        naics_codes: splitCsv(naicsStr),
        past_performance_value_usd: capValue || null,
        evidence_document_id: capDocId || null,
      });
      setCapName("");
      setCapDesc("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add capability");
    }
  };

  const handleInviteMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId) return;
    setError(null);
    try {
      await apiAuth.addMember(activeWorkspaceId, {
        email: invEmail,
        full_name: invName,
        password: invPass,
        role: invRole,
      });
      setInvEmail("");
      setInvName("");
      setInvPass("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add member");
    }
  };

  if (loading) return <LoadingState label="Loading Company Vault & Knowledge Graph..." />;

  return (
    <div className="space-y-6">
      <SectionHeader
        eyebrow="Stage 1 — Organization Onboarding & Evidence Vault"
        title="Company Profile, Vault & Knowledge Graph"
        description="Register legal entity details, upload verified evidence documents, and monitor deterministic readiness."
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

      {/* Readiness KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <KpiTile
          label="Readiness Score"
          value={readiness ? `${readiness.readiness_score}/100` : "—"}
          sub={readiness?.status.toUpperCase() || "NOT ONBOARDED"}
          tone={
            readiness?.status === "ready"
              ? "green"
              : readiness?.status === "action_required"
              ? "orange"
              : "red"
          }
        />
        <KpiTile label="Vault Documents" value={docs.length} tone="blue" />
        <KpiTile label="Certifications" value={certs.length} tone="purple" />
        <KpiTile
          label="Knowledge Graph"
          value={graph ? `${graph.node_count}N / ${graph.edge_count}E` : "0N / 0E"}
          sub={graph ? `${graph.connected_components} comp` : undefined}
          tone="neutral"
        />
      </div>

      {/* Company Profile Form + Readiness Flags */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <SurfaceCard className="lg:col-span-7">
          <div className="bb-label-uppercase text-ink-muted">Legal Entity &amp; Codes</div>
          <h2 className="mt-1 text-base font-bold text-ink-primary">
            Supplier Procurement Profile
          </h2>
          <form onSubmit={handleSaveProfile} className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-xs">
            <div className="sm:col-span-2">
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                Legal Name
              </label>
              <input
                required
                data-testid="company-legal-name"
                value={legalName}
                onChange={(e) => setLegalName(e.target.value)}
                placeholder="Acme Federal Cloud LLC"
                className="w-full rounded-btn border border-border-default px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="bb-label-uppercase block text-ink-secondary mb-1">UEI</label>
              <input
                data-testid="company-uei"
                value={uei}
                onChange={(e) => setUei(e.target.value)}
                placeholder="ACME12345678"
                className="w-full rounded-btn border border-border-default px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                Annual Turnover (USD)
              </label>
              <input
                data-testid="company-turnover"
                value={turnover}
                onChange={(e) => setTurnover(e.target.value)}
                className="w-full rounded-btn border border-border-default px-3 py-2 text-sm tabular-nums-currency"
              />
            </div>
            <div>
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                NAICS Codes (comma-separated)
              </label>
              <input
                data-testid="company-naics"
                value={naicsStr}
                onChange={(e) => setNaicsStr(e.target.value)}
                className="w-full rounded-btn border border-border-default px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                Set-Aside Eligibilities
              </label>
              <input
                data-testid="company-set-asides"
                value={setAsidesStr}
                onChange={(e) => setSetAsidesStr(e.target.value)}
                className="w-full rounded-btn border border-border-default px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                PSC Codes
              </label>
              <input
                value={pscStr}
                onChange={(e) => setPscStr(e.target.value)}
                className="w-full rounded-btn border border-border-default px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                SAM.gov Expiry Date
              </label>
              <input
                type="date"
                value={samExpiry}
                onChange={(e) => setSamExpiry(e.target.value)}
                className="w-full rounded-btn border border-border-default px-3 py-2 text-sm"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="bb-label-uppercase block text-ink-secondary mb-1">
                Services &amp; Capabilities Summary
              </label>
              <textarea
                rows={2}
                data-testid="company-summary"
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                placeholder="Cloud Zero Trust migration, FedRAMP High DevSecOps, ISO 27001"
                className="w-full rounded-btn border border-border-default px-3 py-2 text-sm"
              />
            </div>
            <div className="sm:col-span-2 flex items-center justify-between pt-1">
              <label className="inline-flex items-center gap-2 text-xs font-medium text-ink-secondary">
                <input
                  type="checkbox"
                  checked={samRegistered}
                  onChange={(e) => setSamRegistered(e.target.checked)}
                />
                Active SAM.gov Registration (FAR 52.204-7)
              </label>
              <Button type="submit" variant="primary" data-testid="company-save-btn">
                Save Profile &amp; Sync Graph
              </Button>
            </div>
          </form>
        </SurfaceCard>

        {/* Deterministic Readiness Flags */}
        <SurfaceCard dotted accent="orange" className="lg:col-span-5 space-y-3">
          <div className="bb-label-uppercase text-ink-muted">
            Deterministic Readiness Checks
          </div>
          <h2 className="text-base font-bold text-ink-primary">
            Missing &amp; Expired Evidence Flags
          </h2>
          {readiness && readiness.flags.length > 0 ? (
            <div className="space-y-2 max-h-[320px] overflow-y-auto pr-1">
              {readiness.flags.map((f, i) => (
                <div
                  key={`${f.code}-${i}`}
                  className="rounded-btn border border-border-default bg-surface p-2.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-bold text-ink-primary">{f.code}</span>
                    <Badge tone={f.severity === "critical" ? "red" : "orange"}>
                      {f.severity}
                    </Badge>
                  </div>
                  <p className="mt-1 text-ink-secondary">{f.message}</p>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-ink-secondary">
              {readiness
                ? "All deterministic readiness checks passed."
                : "Save your company profile to evaluate readiness."}
            </p>
          )}
        </SurfaceCard>
      </div>

      {/* Evidence Vault Upload & List */}
      <SurfaceCard>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="bb-label-uppercase text-ink-muted">Evidence Vault</div>
            <h2 className="mt-0.5 text-base font-bold text-ink-primary">
              Upload Verified Documents (PDF / DOCX / XLSX)
            </h2>
          </div>
        </div>
        <form onSubmit={handleUploadDoc} className="mt-4 grid grid-cols-1 sm:grid-cols-5 gap-3 items-end">
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">Type</label>
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className="w-full rounded-btn border border-border-default bg-surface px-2.5 py-2 text-xs"
            >
              <option value="registration">registration</option>
              <option value="iso_cert">iso_cert</option>
              <option value="financial">financial</option>
              <option value="past_performance">past_performance</option>
              <option value="capability">capability</option>
            </select>
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">Title</label>
            <input
              required
              data-testid="doc-title-input"
              value={docTitle}
              onChange={(e) => setDocTitle(e.target.value)}
              placeholder="DHS Cloud Past Perf"
              className="w-full rounded-btn border border-border-default px-2.5 py-2 text-xs"
            />
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">Expiry Date</label>
            <input
              type="date"
              value={docExpiry}
              onChange={(e) => setDocExpiry(e.target.value)}
              className="w-full rounded-btn border border-border-default px-2.5 py-2 text-xs"
            />
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">File</label>
            <input
              type="file"
              required
              data-testid="doc-file-input"
              onChange={(e) => setDocFile(e.target.files?.[0] || null)}
              className="w-full text-xs"
            />
          </div>
          <Button type="submit" variant="green" data-testid="doc-upload-btn">
            <UploadCloud className="h-3.5 w-3.5" />
            Upload &amp; Extract
          </Button>
        </form>

        {docs.length > 0 ? (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs border-t border-border-default">
              <thead>
                <tr className="border-b border-border-default text-ink-muted bb-label-uppercase">
                  <th className="py-2 pr-3">Title</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">SHA-256</th>
                  <th className="py-2">Extracted Preview</th>
                </tr>
              </thead>
              <tbody>
                {docs.map((d) => (
                  <tr key={d.id} className="border-b border-border-subtle">
                    <td className="py-2 pr-3 font-medium text-ink-primary">{d.title}</td>
                    <td className="py-2 pr-3"><Badge tone="blue">{d.doc_type}</Badge></td>
                    <td className="py-2 pr-3">
                      <Badge tone={d.verification_status === "verified" ? "green" : "red"}>
                        {d.verification_status}
                      </Badge>
                    </td>
                    <td className="py-2 pr-3 font-mono text-[11px] text-ink-muted">
                      {d.sha256_hash.slice(0, 12)}...
                    </td>
                    <td className="py-2 text-ink-secondary truncate max-w-xs">
                      {d.extracted_text.slice(0, 90) || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </SurfaceCard>

      {/* Certifications & Capabilities */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <SurfaceCard>
          <div className="bb-label-uppercase text-ink-muted">Certifications</div>
          <form onSubmit={handleAddCert} className="mt-3 flex flex-wrap gap-2">
            <input
              required
              value={certName}
              onChange={(e) => setCertName(e.target.value)}
              placeholder="ISO 27001"
              className="flex-1 min-w-[120px] rounded-btn border border-border-default px-2.5 py-1.5 text-xs"
            />
            <input
              value={certCode}
              onChange={(e) => setCertCode(e.target.value)}
              placeholder="ISO27001"
              className="w-28 rounded-btn border border-border-default px-2.5 py-1.5 text-xs"
            />
            <select
              value={certDocId}
              onChange={(e) => setCertDocId(e.target.value)}
              className="w-36 rounded-btn border border-border-default bg-surface px-2 py-1.5 text-xs"
            >
              <option value="">Link Evidence...</option>
              {docs.map((d) => (
                <option key={d.id} value={d.id}>{d.title}</option>
              ))}
            </select>
            <Button type="submit" variant="primary">Add Cert</Button>
          </form>
          <div className="mt-3 flex flex-wrap gap-2">
            {certs.map((c) => (
              <Badge key={c.id} tone={c.is_active ? "green" : "red"}>
                {c.cert_name} {c.is_active ? "ACTIVE" : "EXPIRED"}
              </Badge>
            ))}
          </div>
        </SurfaceCard>

        <SurfaceCard>
          <div className="bb-label-uppercase text-ink-muted">Capabilities &amp; Past Performance</div>
          <form onSubmit={handleAddCap} className="mt-3 grid grid-cols-2 gap-2">
            <input
              required
              value={capName}
              onChange={(e) => setCapName(e.target.value)}
              placeholder="Zero Trust Cloud Migration"
              className="rounded-btn border border-border-default px-2.5 py-1.5 text-xs"
            />
            <input
              value={capValue}
              onChange={(e) => setCapValue(e.target.value)}
              placeholder="750000.00"
              className="rounded-btn border border-border-default px-2.5 py-1.5 text-xs tabular-nums-currency"
            />
            <input
              value={capDesc}
              onChange={(e) => setCapDesc(e.target.value)}
              placeholder="Description..."
              className="rounded-btn border border-border-default px-2.5 py-1.5 text-xs"
            />
            <div className="flex gap-2">
              <select
                value={capDocId}
                onChange={(e) => setCapDocId(e.target.value)}
                className="flex-1 rounded-btn border border-border-default bg-surface px-2 py-1.5 text-xs"
              >
                <option value="">Link Evidence...</option>
                {docs.map((d) => (
                  <option key={d.id} value={d.id}>{d.title}</option>
                ))}
              </select>
              <Button type="submit" variant="primary">Add</Button>
            </div>
          </form>
          <div className="mt-3 flex flex-wrap gap-2">
            {caps.map((c) => (
              <Badge key={c.id} tone="purple">
                {c.name} {c.past_performance_value_usd ? `($${c.past_performance_value_usd})` : ""}
              </Badge>
            ))}
          </div>
        </SurfaceCard>
      </div>

      {/* Knowledge Graph & RBAC Team */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <SurfaceCard dotted accent="purple">
          <div className="flex items-center justify-between gap-2">
            <div className="bb-label-uppercase text-ink-muted">Company Knowledge Graph</div>
            <Link href="/graph" data-testid="open-graph-alone-btn">
              <Button variant="outline" className="px-2.5 py-1 text-[10px]">
                <Maximize2 className="h-3 w-3" />
                Open Graph Alone
              </Button>
            </Link>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {graph?.nodes.map((n) => (
              <Badge key={n.id} tone="blue">
                {n.node_type}: {n.label}
              </Badge>
            ))}
          </div>
        </SurfaceCard>

        <SurfaceCard>
          <div className="bb-label-uppercase text-ink-muted">Workspace RBAC Team ({members.length})</div>
          <div className="mt-2 space-y-1.5 text-xs">
            {members.map((m) => (
              <div key={m.user_id} className="flex items-center justify-between border-b border-border-subtle py-1">
                <span>{m.full_name} ({m.email})</span>
                <Badge tone="neutral">{m.role}</Badge>
              </div>
            ))}
          </div>
          {activeRole === "admin" ? (
            <form onSubmit={handleInviteMember} className="mt-3 grid grid-cols-2 gap-2">
              <input
                type="email"
                required
                value={invEmail}
                onChange={(e) => setInvEmail(e.target.value)}
                placeholder="member@company.com"
                className="rounded-btn border border-border-default px-2.5 py-1.5 text-xs"
              />
              <input
                required
                value={invName}
                onChange={(e) => setInvName(e.target.value)}
                placeholder="Full Name"
                className="rounded-btn border border-border-default px-2.5 py-1.5 text-xs"
              />
              <input
                type="password"
                required
                minLength={8}
                value={invPass}
                onChange={(e) => setInvPass(e.target.value)}
                placeholder="Temp Password"
                className="rounded-btn border border-border-default px-2.5 py-1.5 text-xs"
              />
              <div className="flex gap-2">
                <select
                  value={invRole}
                  onChange={(e) => setInvRole(e.target.value as Role)}
                  className="flex-1 rounded-btn border border-border-default bg-surface px-2 py-1.5 text-xs"
                >
                  <option value="capture_manager">capture_manager</option>
                  <option value="proposal_lead">proposal_lead</option>
                  <option value="approver">approver</option>
                  <option value="admin">admin</option>
                </select>
                <Button type="submit" variant="outline">Invite</Button>
              </div>
            </form>
          ) : null}
        </SurfaceCard>
      </div>
    </div>
  );
}
