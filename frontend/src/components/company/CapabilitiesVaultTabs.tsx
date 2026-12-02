"use client";

import React, { useState } from "react";
import { Pencil, RefreshCw, RotateCw, Trash2, UploadCloud } from "lucide-react";
import { apiCompany, apiOnboarding } from "@/lib/api";
import type {
  Capability,
  Certification,
  CompanyOffering,
  CompanyPersonnel,
  EvidenceDocument,
  PastPerformanceRecord,
  SubcontractorRecord,
} from "@/lib/types";
import { Badge, Button, SurfaceCard } from "@/components/ui/Primitives";

export function CapabilitiesOfferingsTab({
  wsId,
  caps,
  offerings,
  pastPerf,
  personnel,
  subs,
  docs,
  onReload,
}: {
  wsId: string;
  caps: Capability[];
  offerings: CompanyOffering[];
  pastPerf: PastPerformanceRecord[];
  personnel: CompanyPersonnel[];
  subs: SubcontractorRecord[];
  docs: EvidenceDocument[];
  onReload: () => Promise<void>;
}) {
  const [capName, setCapName] = useState("");
  const [capValue, setCapValue] = useState("");
  const [capDesc, setCapDesc] = useState("");
  const [capDocId, setCapDocId] = useState("");
  const [editCapId, setEditCapId] = useState<string | null>(null);
  const [editCapName, setEditCapName] = useState("");

  const [ppTitle, setPpTitle] = useState("");
  const [ppContract, setPpContract] = useState("");
  const [ppAgency, setPpAgency] = useState("");
  const [ppVal, setPpVal] = useState("750000.00");
  const [editPpId, setEditPpId] = useState<string | null>(null);
  const [editPpTitle, setEditPpTitle] = useState("");

  return (
    <div className="space-y-6 text-xs">
      {/* Capabilities CRUD */}
      <SurfaceCard className="space-y-3">
        <div className="bb-label-uppercase text-ink-muted">Technical Capabilities ({caps.length})</div>
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
          <input value={capName} onChange={(e) => setCapName(e.target.value)} placeholder="Capability Name" className="rounded-btn border border-border-default px-2.5 py-1.5" />
          <input value={capValue} onChange={(e) => setCapValue(e.target.value)} placeholder="Value USD (optional)" className="rounded-btn border border-border-default px-2.5 py-1.5 tabular-nums-currency" />
          <input value={capDesc} onChange={(e) => setCapDesc(e.target.value)} placeholder="Description" className="rounded-btn border border-border-default px-2.5 py-1.5" />
          <div className="flex gap-1.5">
            <select value={capDocId} onChange={(e) => setCapDocId(e.target.value)} className="flex-1 rounded-btn border border-border-default bg-surface px-2 py-1.5">
              <option value="">Link Evidence...</option>
              {docs.map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}
            </select>
            <Button variant="primary" onClick={async () => { if (!capName.trim()) return; await apiCompany.createCapability(wsId, { name: capName, category: "past_performance", description: capDesc, naics_codes: [], past_performance_value_usd: capValue || null, evidence_document_id: capDocId || null }); setCapName(""); setCapDesc(""); setCapValue(""); await onReload(); }}>Add</Button>
          </div>
        </div>
        <div className="space-y-1.5">
          {caps.map((c) => (
            <div key={c.id} className="flex items-center justify-between gap-2 border-b border-border-subtle py-1.5">
              {editCapId === c.id ? (
                <div className="flex-1 flex gap-2">
                  <input value={editCapName} onChange={(e) => setEditCapName(e.target.value)} className="flex-1 rounded-btn border border-border-default px-2 py-1" />
                  <Button variant="green" className="px-2 py-1" onClick={async () => { await apiOnboarding.updateCapability(wsId, c.id, { name: editCapName }); setEditCapId(null); await onReload(); }}>Save</Button>
                </div>
              ) : (
                <>
                  <div>
                    <span className="font-semibold">{c.name}</span>{" "}
                    {c.past_performance_value_usd ? <Badge tone="purple">${c.past_performance_value_usd}</Badge> : null}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button type="button" title="Edit capability" onClick={() => { setEditCapId(c.id); setEditCapName(c.name); }} className="p-1 text-ink-muted hover:text-ink-primary"><Pencil className="h-3.5 w-3.5" /></button>
                    <button type="button" title="Archive capability" onClick={async () => { await apiOnboarding.archiveCapability(wsId, c.id, "Removed capability"); await onReload(); }} className="p-1 text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      </SurfaceCard>

      {/* Past Performance CRUD */}
      <SurfaceCard className="space-y-3">
        <div className="bb-label-uppercase text-ink-muted">Past Performance &amp; Contracts ({pastPerf.length})</div>
        <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
          <input value={ppTitle} onChange={(e) => setPpTitle(e.target.value)} placeholder="Project Title" className="rounded-btn border border-border-default px-2.5 py-1.5" />
          <input value={ppContract} onChange={(e) => setPpContract(e.target.value)} placeholder="Contract #" className="rounded-btn border border-border-default px-2.5 py-1.5" />
          <input value={ppAgency} onChange={(e) => setPpAgency(e.target.value)} placeholder="Agency" className="rounded-btn border border-border-default px-2.5 py-1.5" />
          <input value={ppVal} onChange={(e) => setPpVal(e.target.value)} placeholder="Value USD" className="rounded-btn border border-border-default px-2.5 py-1.5 tabular-nums-currency" />
          <Button variant="outline" onClick={async () => { if (!ppTitle.trim() || !ppContract.trim()) return; await apiOnboarding.createPastPerformance(wsId, { project_title: ppTitle, contract_number: ppContract, agency_name: ppAgency || "Federal Agency", contract_value_usd: ppVal }); setPpTitle(""); setPpContract(""); await onReload(); }}>Add Contract</Button>
        </div>
        {pastPerf.map((p) => (
          <div key={p.id} className="flex items-center justify-between gap-2 border-b border-border-subtle py-1.5">
            {editPpId === p.id ? (
              <div className="flex-1 flex gap-2">
                <input value={editPpTitle} onChange={(e) => setEditPpTitle(e.target.value)} className="flex-1 rounded-btn border border-border-default px-2 py-1" />
                <Button variant="green" className="px-2 py-1" onClick={async () => { await apiOnboarding.updatePastPerformance(wsId, p.id, { project_title: editPpTitle }); setEditPpId(null); await onReload(); }}>Save</Button>
              </div>
            ) : (
              <>
                <div>
                  <span className="font-mono font-semibold">{p.contract_number}</span> · {p.project_title} · {p.agency_name} (${p.contract_value_usd})
                </div>
                <div className="flex items-center gap-1.5">
                  <button type="button" title="Edit past performance" onClick={() => { setEditPpId(p.id); setEditPpTitle(p.project_title); }} className="p-1 text-ink-muted hover:text-ink-primary"><Pencil className="h-3.5 w-3.5" /></button>
                  <button type="button" title="Archive past performance" onClick={async () => { await apiOnboarding.archivePastPerformance(wsId, p.id, "Archived past performance"); await onReload(); }} className="p-1 text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
                </div>
              </>
            )}
          </div>
        ))}
      </SurfaceCard>

      {/* Offerings, Personnel & Subcontractors */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <SurfaceCard className="space-y-2">
          <div className="bb-label-uppercase text-ink-muted">Offerings ({offerings.length})</div>
          {offerings.map((o) => (
            <div key={o.id} className="flex justify-between border-b border-border-subtle py-1">
              <span>{o.name} ({o.offering_type})</span>
              <button type="button" onClick={async () => { await apiOnboarding.archiveOffering(wsId, o.id, "Archived offering"); await onReload(); }} className="text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
            </div>
          ))}
        </SurfaceCard>
        <SurfaceCard className="space-y-2">
          <div className="bb-label-uppercase text-ink-muted">Key Personnel ({personnel.length})</div>
          {personnel.map((p) => (
            <div key={p.id} className="flex justify-between border-b border-border-subtle py-1">
              <span>{p.full_name} · {p.title}</span>
              <button type="button" onClick={async () => { await apiOnboarding.archivePersonnel(wsId, p.id, "Archived personnel"); await onReload(); }} className="text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
            </div>
          ))}
        </SurfaceCard>
        <SurfaceCard className="space-y-2">
          <div className="bb-label-uppercase text-ink-muted">Subcontractors ({subs.length})</div>
          {subs.map((s) => (
            <div key={s.id} className="flex justify-between border-b border-border-subtle py-1">
              <span>{s.legal_name} ({s.capability_role})</span>
              <button type="button" onClick={async () => { await apiOnboarding.archiveSubcontractor(wsId, s.id, "Archived subcontractor"); await onReload(); }} className="text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
            </div>
          ))}
        </SurfaceCard>
      </div>
    </div>
  );
}

export function EvidenceVaultTab({
  wsId,
  docs,
  onReload,
}: {
  wsId: string;
  docs: EvidenceDocument[];
  onReload: () => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [docType, setDocType] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [supersedesId, setSupersedesId] = useState("");
  const [uploading, setUploading] = useState(false);

  const [editDocId, setEditDocId] = useState<string | null>(null);
  const [editDocTitle, setEditDocTitle] = useState("");
  const [versions, setVersions] = useState<EvidenceDocument[]>([]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      if (title.trim()) fd.append("title", title.trim());
      if (docType.trim()) fd.append("doc_type", docType.trim());
      if (supersedesId) fd.append("supersedes_document_id", supersedesId);
      await apiOnboarding.ingestDocument(wsId, fd);
      setTitle("");
      setFile(null);
      setSupersedesId("");
      await onReload();
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-6 text-xs">
      <SurfaceCard>
        <div className="bb-label-uppercase text-ink-muted">Intelligent Evidence Vault Upload &amp; Versioning</div>
        <form onSubmit={handleUpload} className="mt-3 grid grid-cols-1 md:grid-cols-5 gap-2.5 items-end">
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Document Title" className="rounded-btn border border-border-default px-3 py-2" />
          <select value={docType} onChange={(e) => setDocType(e.target.value)} className="rounded-btn border border-border-default bg-surface px-2.5 py-2">
            <option value="">Auto-Classify</option>
            <option value="registration">SAM.gov Registration</option>
            <option value="certification">Certification</option>
            <option value="financial_statement">Financial Statement</option>
            <option value="past_performance">Past Performance</option>
            <option value="capability_statement">Capability Statement</option>
          </select>
          <select value={supersedesId} onChange={(e) => setSupersedesId(e.target.value)} className="rounded-btn border border-border-default bg-surface px-2.5 py-2">
            <option value="">New Document (v1)</option>
            {docs.map((d) => <option key={d.id} value={d.id}>Supersede: {d.title}</option>)}
          </select>
          <input type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-xs" />
          <Button type="submit" variant="green" disabled={uploading || !file}>
            <UploadCloud className="h-3.5 w-3.5" />
            {uploading ? "Parsing..." : "Upload & Parse"}
          </Button>
        </form>
      </SurfaceCard>

      <SurfaceCard className="space-y-2">
        <div className="bb-label-uppercase text-ink-muted">Vault Documents ({docs.length})</div>
        {docs.map((d) => (
          <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle py-2">
            {editDocId === d.id ? (
              <div className="flex-1 flex gap-2">
                <input value={editDocTitle} onChange={(e) => setEditDocTitle(e.target.value)} className="flex-1 rounded-btn border border-border-default px-2 py-1" />
                <Button variant="green" className="px-2.5 py-1" onClick={async () => { await apiOnboarding.updateDocument(wsId, d.id, { title: editDocTitle }); setEditDocId(null); await onReload(); }}>Save</Button>
              </div>
            ) : (
              <>
                <div>
                  <span className="font-semibold text-ink-primary">{d.title}</span>{" "}
                  <Badge tone="neutral">{d.doc_type}</Badge>{" "}
                  <Badge tone="green">SHA-256: {d.sha256_hash.slice(0, 10)}</Badge>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button variant="outline" className="px-2 py-1 text-[10px]" onClick={async () => { await apiOnboarding.reextractDocument(wsId, d.id); await onReload(); }}>
                    <RefreshCw className="h-3 w-3" />
                    Re-Extract
                  </Button>
                  <Button variant="outline" className="px-2 py-1 text-[10px]" onClick={async () => { setVersions(await apiOnboarding.listDocumentVersions(wsId, d.id)); }}>
                    Versions
                  </Button>
                  <button type="button" title="Edit document" onClick={() => { setEditDocId(d.id); setEditDocTitle(d.title); }} className="p-1 text-ink-muted hover:text-ink-primary"><Pencil className="h-3.5 w-3.5" /></button>
                  <button type="button" title="Archive document" onClick={async () => { await apiOnboarding.archiveDocument(wsId, d.id, "Archived from vault"); await onReload(); }} className="p-1 text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
                </div>
              </>
            )}
          </div>
        ))}
        {versions.length > 0 && (
          <div className="mt-3 rounded-btn border border-border-default bg-canvas p-3">
            <div className="bb-label-uppercase text-ink-muted mb-1">Version History</div>
            {versions.map((v) => (
              <div key={v.id} className="text-[11px] font-mono py-0.5">
                {v.title} · {v.sha256_hash.slice(0, 12)} · {new Date(v.created_at).toLocaleString()}
              </div>
            ))}
          </div>
        )}
      </SurfaceCard>
    </div>
  );
}

export function CertificationsManagerTab({
  wsId,
  certs,
  docs,
  onReload,
}: {
  wsId: string;
  certs: Certification[];
  docs: EvidenceDocument[];
  onReload: () => Promise<void>;
}) {
  const [certName, setCertName] = useState("");
  const [certCode, setCertCode] = useState("");
  const [certExpiry, setCertExpiry] = useState("");
  const [certDocId, setCertDocId] = useState("");
  const [editId, setEditId] = useState<string | null>(null);
  const [editCode, setEditCode] = useState("");

  return (
    <SurfaceCard className="space-y-4 text-xs">
      <div className="bb-label-uppercase text-ink-muted">Certifications &amp; Temporal Renewal ({certs.length})</div>
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
        <input value={certName} onChange={(e) => setCertName(e.target.value)} placeholder="ISO/IEC 27001:2022" className="rounded-btn border border-border-default px-2.5 py-1.5" />
        <input value={certCode} onChange={(e) => setCertCode(e.target.value)} placeholder="Cert Number" className="rounded-btn border border-border-default px-2.5 py-1.5" />
        <input type="date" value={certExpiry} onChange={(e) => setCertExpiry(e.target.value)} className="rounded-btn border border-border-default px-2.5 py-1.5" />
        <div className="flex gap-1.5">
          <select value={certDocId} onChange={(e) => setCertDocId(e.target.value)} className="flex-1 rounded-btn border border-border-default bg-surface px-2 py-1.5">
            <option value="">Link Evidence...</option>
            {docs.map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}
          </select>
          <Button variant="primary" onClick={async () => { if (!certName.trim()) return; await apiCompany.createCertification(wsId, { cert_name: certName, cert_code: certCode || null, expiry_date: certExpiry || null, evidence_document_id: certDocId || null }); setCertName(""); setCertCode(""); await onReload(); }}>Add</Button>
        </div>
      </div>

      {certs.map((c) => (
        <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle py-2">
          {editId === c.id ? (
            <div className="flex-1 flex gap-2">
              <input value={editCode} onChange={(e) => setEditCode(e.target.value)} placeholder="Cert Code" className="rounded-btn border border-border-default px-2 py-1" />
              <Button variant="green" className="px-2.5 py-1" onClick={async () => { await apiOnboarding.updateCertification(wsId, c.id, { cert_code: editCode }); setEditId(null); await onReload(); }}>Save</Button>
            </div>
          ) : (
            <>
              <div>
                <span className="font-semibold">{c.cert_name}</span>{" "}
                {c.cert_code ? <span className="font-mono text-ink-muted">({c.cert_code})</span> : null}{" "}
                <Badge tone={c.is_active ? "green" : "neutral"}>{c.is_active ? "Active" : "Superseded"}</Badge>{" "}
                {c.expiry_date ? <span className="text-ink-muted">Exp: {c.expiry_date}</span> : null}
              </div>
              <div className="flex items-center gap-1.5">
                <Button
                  variant="outline"
                  className="px-2 py-1 text-[10px]"
                  onClick={async () => {
                    const nextYear = new Date();
                    nextYear.setFullYear(nextYear.getFullYear() + 2);
                    await apiOnboarding.renewCertification(wsId, c.id, { expiry_date: nextYear.toISOString().slice(0, 10) });
                    await onReload();
                  }}
                >
                  <RotateCw className="h-3 w-3" />
                  Renew (+2y)
                </Button>
                <button type="button" title="Edit cert" onClick={() => { setEditId(c.id); setEditCode(c.cert_code || ""); }} className="p-1 text-ink-muted hover:text-ink-primary"><Pencil className="h-3.5 w-3.5" /></button>
                <button type="button" title="Archive cert" onClick={async () => { await apiOnboarding.archiveCertification(wsId, c.id, "Archived certification"); await onReload(); }} className="p-1 text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
              </div>
            </>
          )}
        </div>
      ))}
    </SurfaceCard>
  );
}
