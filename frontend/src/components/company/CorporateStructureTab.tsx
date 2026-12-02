"use client";

import React, { useState } from "react";
import { Pencil, Trash2 } from "lucide-react";
import { apiOnboarding } from "@/lib/api";
import type {
  CompanyAddress,
  CompanyClassification,
  FinancialRecord,
  LegalEntity,
  OwnershipRecord,
} from "@/lib/types";
import { Badge, Button, SurfaceCard } from "@/components/ui/Primitives";

export function CorporateStructureTab({
  wsId,
  legalName,
  setLegalName,
  uei,
  setUei,
  cageCode,
  setCageCode,
  samRegistered,
  setSamRegistered,
  samExpiry,
  setSamExpiry,
  turnover,
  setTurnover,
  naicsStr,
  setNaicsStr,
  pscStr,
  setPscStr,
  setAsidesStr,
  setSetAsidesStr,
  servicesStr,
  setServicesStr,
  geographiesStr,
  setGeographiesStr,
  summary,
  setSummary,
  onSaveProfile,
  legalEntities,
  addresses,
  ownership,
  classifications,
  financials,
  onReload,
}: {
  wsId: string;
  legalName: string;
  setLegalName: (v: string) => void;
  uei: string;
  setUei: (v: string) => void;
  cageCode: string;
  setCageCode: (v: string) => void;
  samRegistered: boolean;
  setSamRegistered: (v: boolean) => void;
  samExpiry: string;
  setSamExpiry: (v: string) => void;
  turnover: string;
  setTurnover: (v: string) => void;
  naicsStr: string;
  setNaicsStr: (v: string) => void;
  pscStr: string;
  setPscStr: (v: string) => void;
  setAsidesStr: string;
  setSetAsidesStr: (v: string) => void;
  servicesStr: string;
  setServicesStr: (v: string) => void;
  geographiesStr: string;
  setGeographiesStr: (v: string) => void;
  summary: string;
  setSummary: (v: string) => void;
  onSaveProfile: (e: React.FormEvent) => void;
  legalEntities: LegalEntity[];
  addresses: CompanyAddress[];
  ownership: OwnershipRecord[];
  classifications: CompanyClassification[];
  financials: FinancialRecord[];
  onReload: () => Promise<void>;
}) {
  const [editEntityId, setEditEntityId] = useState<string | null>(null);
  const [editEntityName, setEditEntityName] = useState("");
  const [newEntityName, setNewEntityName] = useState("");
  const [newEntityRole, setNewEntityRole] = useState<"parent_company" | "subsidiary" | "affiliate">("subsidiary");

  const [newAddrLine1, setNewAddrLine1] = useState("");
  const [newAddrCity, setNewAddrCity] = useState("");
  const [newAddrState, setNewAddrState] = useState("VA");
  const [newAddrZip, setNewAddrZip] = useState("");

  const [newFinYear, setNewFinYear] = useState(2025);
  const [newFinRev, setNewFinRev] = useState("8500000.00");
  const [editFinId, setEditFinId] = useState<string | null>(null);
  const [editFinRev, setEditFinRev] = useState("");

  return (
    <div className="space-y-6">
      {/* Primary Company Profile Form (preserves Stage 1 testids) */}
      <SurfaceCard>
        <div className="bb-label-uppercase text-ink-muted">Primary Legal Entity & Federal Profile</div>
        <form onSubmit={onSaveProfile} className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">Legal Name</label>
            <input
              required
              data-testid="company-legal-name"
              value={legalName}
              onChange={(e) => setLegalName(e.target.value)}
              className="w-full rounded-btn border border-border-default px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">UEI</label>
            <input
              data-testid="company-uei"
              value={uei}
              onChange={(e) => setUei(e.target.value)}
              className="w-full rounded-btn border border-border-default px-3 py-2 text-xs font-mono"
            />
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">CAGE Code</label>
            <input
              value={cageCode}
              onChange={(e) => setCageCode(e.target.value)}
              className="w-full rounded-btn border border-border-default px-3 py-2 text-xs font-mono"
            />
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">Annual Turnover (USD)</label>
            <input
              value={turnover}
              onChange={(e) => setTurnover(e.target.value)}
              className="w-full rounded-btn border border-border-default px-3 py-2 text-xs tabular-nums-currency"
            />
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">SAM Expiry Date</label>
            <input
              type="date"
              value={samExpiry}
              onChange={(e) => setSamExpiry(e.target.value)}
              className="w-full rounded-btn border border-border-default px-3 py-2 text-xs"
            />
          </div>
          <div className="flex items-end pb-2">
            <label className="flex items-center gap-2 text-xs font-medium">
              <input type="checkbox" checked={samRegistered} onChange={(e) => setSamRegistered(e.target.checked)} />
              SAM.gov Active (FAR 52.204-7)
            </label>
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">NAICS Codes</label>
            <input value={naicsStr} onChange={(e) => setNaicsStr(e.target.value)} className="w-full rounded-btn border border-border-default px-3 py-2 text-xs" />
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">PSC Codes</label>
            <input value={pscStr} onChange={(e) => setPscStr(e.target.value)} className="w-full rounded-btn border border-border-default px-3 py-2 text-xs" />
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">Set-Asides</label>
            <input value={setAsidesStr} onChange={(e) => setSetAsidesStr(e.target.value)} className="w-full rounded-btn border border-border-default px-3 py-2 text-xs" />
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">Services</label>
            <input value={servicesStr} onChange={(e) => setServicesStr(e.target.value)} className="w-full rounded-btn border border-border-default px-3 py-2 text-xs" />
          </div>
          <div>
            <label className="bb-label-uppercase block text-ink-secondary mb-1">Geographies</label>
            <input value={geographiesStr} onChange={(e) => setGeographiesStr(e.target.value)} className="w-full rounded-btn border border-border-default px-3 py-2 text-xs" />
          </div>
          <div className="sm:col-span-2 lg:col-span-3">
            <label className="bb-label-uppercase block text-ink-secondary mb-1">Capabilities Summary</label>
            <textarea
              rows={2}
              data-testid="company-summary"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              className="w-full rounded-btn border border-border-default px-3 py-2 text-xs"
            />
          </div>
          <div className="sm:col-span-2 lg:col-span-3">
            <Button type="submit" variant="primary">Save Profile &amp; Sync Graph</Button>
          </div>
        </form>
      </SurfaceCard>

      {/* Corporate Hierarchy (Parent/Subsidiary) & Financials CRUD */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 text-xs">
        <SurfaceCard className="space-y-3">
          <div className="bb-label-uppercase text-ink-muted">Corporate Entities ({legalEntities.length})</div>
          <div className="flex gap-2">
            <select value={newEntityRole} onChange={(e) => setNewEntityRole(e.target.value as typeof newEntityRole)} className="rounded-btn border border-border-default bg-surface px-2 py-1.5">
              <option value="parent_company">Parent</option>
              <option value="subsidiary">Subsidiary</option>
              <option value="affiliate">Affiliate</option>
            </select>
            <input value={newEntityName} onChange={(e) => setNewEntityName(e.target.value)} placeholder="Entity Legal Name" className="flex-1 rounded-btn border border-border-default px-2.5 py-1.5" />
            <Button variant="outline" onClick={async () => { if (!newEntityName.trim()) return; await apiOnboarding.createLegalEntity(wsId, { entity_role: newEntityRole, legal_name: newEntityName }); setNewEntityName(""); await onReload(); }}>Add</Button>
          </div>
          {legalEntities.map((le) => (
            <div key={le.id} className="flex items-center justify-between gap-2 border-b border-border-subtle py-1.5">
              {editEntityId === le.id ? (
                <div className="flex-1 flex gap-1.5">
                  <input value={editEntityName} onChange={(e) => setEditEntityName(e.target.value)} className="flex-1 rounded-btn border border-border-default px-2 py-1" />
                  <Button variant="green" className="px-2 py-1" onClick={async () => { await apiOnboarding.updateLegalEntity(wsId, le.id, { legal_name: editEntityName }); setEditEntityId(null); await onReload(); }}>Save</Button>
                </div>
              ) : (
                <>
                  <div>
                    <span className="font-semibold">{le.legal_name}</span>{" "}
                    <Badge tone="blue">{le.entity_role}</Badge>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button type="button" title="Edit entity" onClick={() => { setEditEntityId(le.id); setEditEntityName(le.legal_name); }} className="p-1 text-ink-muted hover:text-ink-primary"><Pencil className="h-3.5 w-3.5" /></button>
                    {le.entity_role !== "company" && (
                      <button type="button" title="Archive entity" onClick={async () => { await apiOnboarding.archiveLegalEntity(wsId, le.id, "Archived from corporate structure"); await onReload(); }} className="p-1 text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
                    )}
                  </div>
                </>
              )}
            </div>
          ))}
        </SurfaceCard>

        <SurfaceCard className="space-y-3">
          <div className="bb-label-uppercase text-ink-muted">Multi-Year Financials ({financials.length})</div>
          <div className="flex gap-2">
            <input type="number" value={newFinYear} onChange={(e) => setNewFinYear(Number(e.target.value))} className="w-20 rounded-btn border border-border-default px-2 py-1.5" />
            <input value={newFinRev} onChange={(e) => setNewFinRev(e.target.value)} placeholder="Revenue USD" className="flex-1 rounded-btn border border-border-default px-2.5 py-1.5 tabular-nums-currency" />
            <Button variant="outline" onClick={async () => { await apiOnboarding.createFinancial(wsId, { fiscal_year: newFinYear, annual_revenue_usd: newFinRev, is_audited: true }); await onReload(); }}>Add FY</Button>
          </div>
          {financials.map((f) => (
            <div key={f.id} className="flex items-center justify-between gap-2 border-b border-border-subtle py-1.5">
              {editFinId === f.id ? (
                <div className="flex-1 flex gap-1.5">
                  <input value={editFinRev} onChange={(e) => setEditFinRev(e.target.value)} className="flex-1 rounded-btn border border-border-default px-2 py-1 tabular-nums-currency" />
                  <Button variant="green" className="px-2 py-1" onClick={async () => { await apiOnboarding.updateFinancial(wsId, f.id, { annual_revenue_usd: editFinRev }); setEditFinId(null); await onReload(); }}>Save</Button>
                </div>
              ) : (
                <>
                  <span>FY{f.fiscal_year} · <strong className="tabular-nums-currency">${f.annual_revenue_usd}</strong></span>
                  <div className="flex items-center gap-1.5">
                    <button type="button" title="Edit financial" onClick={() => { setEditFinId(f.id); setEditFinRev(f.annual_revenue_usd); }} className="p-1 text-ink-muted hover:text-ink-primary"><Pencil className="h-3.5 w-3.5" /></button>
                    <button type="button" title="Archive financial" onClick={async () => { await apiOnboarding.archiveFinancial(wsId, f.id, "Archived financial record"); await onReload(); }} className="p-1 text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
                  </div>
                </>
              )}
            </div>
          ))}
        </SurfaceCard>
      </div>

      {/* Addresses, Ownership & Classifications */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 text-xs">
        <SurfaceCard className="space-y-2">
          <div className="bb-label-uppercase text-ink-muted">Addresses ({addresses.length})</div>
          <div className="flex gap-1.5">
            <input value={newAddrLine1} onChange={(e) => setNewAddrLine1(e.target.value)} placeholder="Street" className="flex-1 rounded-btn border border-border-default px-2 py-1" />
            <input value={newAddrCity} onChange={(e) => setNewAddrCity(e.target.value)} placeholder="City" className="w-24 rounded-btn border border-border-default px-2 py-1" />
            <input value={newAddrState} onChange={(e) => setNewAddrState(e.target.value)} placeholder="ST" className="w-12 rounded-btn border border-border-default px-1.5 py-1" />
            <input value={newAddrZip} onChange={(e) => setNewAddrZip(e.target.value)} placeholder="ZIP" className="w-16 rounded-btn border border-border-default px-1.5 py-1" />
            <Button variant="outline" className="px-2 py-1" onClick={async () => { if (!newAddrLine1.trim()) return; await apiOnboarding.createAddress(wsId, { line1: newAddrLine1, city: newAddrCity || "Reston", state: newAddrState || "VA", postal_code: newAddrZip || "20190" }); setNewAddrLine1(""); await onReload(); }}>Add</Button>
          </div>
          {addresses.map((a) => (
            <div key={a.id} className="flex justify-between border-b border-border-subtle py-1">
              <span>{a.line1}, {a.city}, {a.state}</span>
              <button type="button" onClick={async () => { await apiOnboarding.archiveAddress(wsId, a.id, "Archived address"); await onReload(); }} className="text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
            </div>
          ))}
        </SurfaceCard>
        <SurfaceCard className="space-y-2">
          <div className="bb-label-uppercase text-ink-muted">Ownership ({ownership.length})</div>
          {ownership.map((o) => (
            <div key={o.id} className="flex justify-between border-b border-border-subtle py-1">
              <span>{o.owner_name} ({o.ownership_pct}%)</span>
              <button type="button" onClick={async () => { await apiOnboarding.archiveOwnership(wsId, o.id, "Archived ownership"); await onReload(); }} className="text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
            </div>
          ))}
        </SurfaceCard>
        <SurfaceCard className="space-y-2">
          <div className="bb-label-uppercase text-ink-muted">Classifications ({classifications.length})</div>
          {classifications.map((c) => (
            <div key={c.id} className="flex justify-between border-b border-border-subtle py-1">
              <span>{c.classification_type}: {c.code}</span>
              <button type="button" onClick={async () => { await apiOnboarding.archiveClassification(wsId, c.id, "Archived classification"); await onReload(); }} className="text-ink-muted hover:text-[#B91C1C]"><Trash2 className="h-3.5 w-3.5" /></button>
            </div>
          ))}
        </SurfaceCard>
      </div>
    </div>
  );
}
