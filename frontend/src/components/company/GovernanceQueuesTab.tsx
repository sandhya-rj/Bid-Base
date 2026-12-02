"use client";

import React, { useState } from "react";
import { Trash2 } from "lucide-react";
import { apiAuth, apiKg, apiOnboarding } from "@/lib/api";
import type {
  AuditRecord,
  ComplianceRuleConfig,
  EntityResolutionCandidate,
  KnowledgeConflict,
  Role,
  WorkspaceMembership,
} from "@/lib/types";
import { Badge, Button, SurfaceCard } from "@/components/ui/Primitives";

export function EntityResolutionConflictsTab({
  wsId,
  erQueue,
  conflicts,
  onReload,
}: {
  wsId: string;
  erQueue: EntityResolutionCandidate[];
  conflicts: KnowledgeConflict[];
  onReload: () => Promise<void>;
}) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 text-xs">
      <SurfaceCard className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="bb-label-uppercase text-ink-muted">Entity Resolution HITL Queue ({erQueue.length})</div>
          <Button variant="outline" onClick={async () => { await apiKg.rebuild(wsId); await onReload(); }}>Run Resolver</Button>
        </div>
        {erQueue.length === 0 ? (
          <p className="text-ink-muted">No ambiguous entity pairs pending review.</p>
        ) : (
          erQueue.map((c) => (
            <div key={c.id} className="rounded-btn border border-border-default bg-canvas p-3 space-y-2">
              <div className="flex items-center justify-between">
                <Badge tone="orange">Match Prob: {(Number(c.match_probability) * 100).toFixed(1)}%</Badge>
                <span className="font-mono text-[11px]">{c.entity_type}</span>
              </div>
              <div className="font-semibold">
                {String(c.feature_weights_json?.left_label || c.source_node_id)} &harr;{" "}
                {String(c.feature_weights_json?.right_label || c.target_node_id)}
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Button variant="green" className="px-2.5 py-1 text-[10px]" onClick={async () => { await apiKg.resolveCandidate(wsId, c.id, { action: "merge", rationale: "Confirmed canonical alias" }); await onReload(); }}>Merge into Canonical</Button>
                <Button variant="outline" className="px-2.5 py-1 text-[10px]" onClick={async () => { await apiKg.resolveCandidate(wsId, c.id, { action: "link_parent_subsidiary", rationale: "Parent/subsidiary relationship" }); await onReload(); }}>Link Parent/Sub</Button>
                <Button variant="outline" className="px-2.5 py-1 text-[10px]" onClick={async () => { await apiKg.resolveCandidate(wsId, c.id, { action: "keep_separate", rationale: "Distinct legal entities" }); await onReload(); }}>Keep Separate</Button>
              </div>
            </div>
          ))
        )}
      </SurfaceCard>

      <SurfaceCard className="space-y-3">
        <div className="bb-label-uppercase text-ink-muted">Cross-Document Conflicts ({conflicts.length})</div>
        {conflicts.length === 0 ? (
          <p className="text-ink-muted">No open contradictions across documents or profile facts.</p>
        ) : (
          conflicts.map((cf) => (
            <div key={cf.id} className="rounded-btn border border-[#FECACA] bg-[#FEF2F2] p-3 space-y-2">
              <div className="flex items-center justify-between">
                <Badge tone="red">{cf.conflict_type}</Badge>
                <span className="font-mono font-semibold">{cf.field_name}</span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-[11px]">
                <div className="rounded-btn bg-surface p-2 border border-border-default">
                  <div className="text-ink-muted">Left Fact</div>
                  <div className="font-bold">{cf.left_value}</div>
                </div>
                <div className="rounded-btn bg-surface p-2 border border-border-default">
                  <div className="text-ink-muted">Right Fact</div>
                  <div className="font-bold">{cf.right_value}</div>
                </div>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Button variant="primary" className="px-2.5 py-1 text-[10px]" onClick={async () => { await apiKg.resolveConflict(wsId, cf.id, { choice: "accept_left", rationale: "Accepted primary evidence fact" }); await onReload(); }}>Accept Left</Button>
                <Button variant="outline" className="px-2.5 py-1 text-[10px]" onClick={async () => { await apiKg.resolveConflict(wsId, cf.id, { choice: "accept_right", rationale: "Accepted profile/secondary fact" }); await onReload(); }}>Accept Right</Button>
                <Button variant="outline" className="px-2.5 py-1 text-[10px]" onClick={async () => { await apiKg.resolveConflict(wsId, cf.id, { choice: "mark_resolved", rationale: "Reviewed and acknowledged" }); await onReload(); }}>Mark Resolved</Button>
              </div>
            </div>
          ))
        )}
      </SurfaceCard>
    </div>
  );
}

export function ComplianceRbacAuditTab({
  wsId,
  activeRole,
  members,
  rules,
  auditLogs,
  onReload,
}: {
  wsId: string;
  activeRole: Role | null;
  members: WorkspaceMembership[];
  rules: ComplianceRuleConfig[];
  auditLogs: AuditRecord[];
  onReload: () => Promise<void>;
}) {
  const [invEmail, setInvEmail] = useState("");
  const [invName, setInvName] = useState("");
  const [invPass, setInvPass] = useState("");
  const [invRole, setInvRole] = useState<Role>("capture_manager");

  return (
    <div className="space-y-6 text-xs">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <SurfaceCard className="space-y-3">
          <div className="bb-label-uppercase text-ink-muted">Workspace RBAC Team ({members.length})</div>
          {members.map((m) => (
            <div key={m.user_id} className="flex items-center justify-between gap-2 border-b border-border-subtle py-1.5">
              <div>
                <span className="font-semibold">{m.full_name}</span> ({m.email})
              </div>
              <div className="flex items-center gap-1.5">
                {activeRole === "admin" ? (
                  <>
                    <select
                      value={m.role}
                      onChange={async (e) => {
                        await apiOnboarding.updateMember(wsId, m.user_id, { role: e.target.value as Role });
                        await onReload();
                      }}
                      className="rounded-btn border border-border-default bg-surface px-2 py-1 text-[11px]"
                    >
                      <option value="admin">admin</option>
                      <option value="capture_manager">capture_manager</option>
                      <option value="proposal_lead">proposal_lead</option>
                      <option value="approver">approver</option>
                    </select>
                    <button
                      type="button"
                      title="Deactivate member"
                      onClick={async () => {
                        await apiOnboarding.removeMember(wsId, m.user_id);
                        await onReload();
                      }}
                      className="p-1 text-ink-muted hover:text-[#B91C1C]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </>
                ) : (
                  <Badge tone="neutral">{m.role}</Badge>
                )}
              </div>
            </div>
          ))}
          {activeRole === "admin" && (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                await apiAuth.inviteMember(wsId, { email: invEmail, full_name: invName, password: invPass, role: invRole });
                setInvEmail("");
                setInvName("");
                setInvPass("");
                await onReload();
              }}
              className="grid grid-cols-2 gap-2 pt-2"
            >
              <input type="email" required value={invEmail} onChange={(e) => setInvEmail(e.target.value)} placeholder="member@company.com" className="rounded-btn border border-border-default px-2.5 py-1.5" />
              <input required value={invName} onChange={(e) => setInvName(e.target.value)} placeholder="Full Name" className="rounded-btn border border-border-default px-2.5 py-1.5" />
              <input type="password" required minLength={8} value={invPass} onChange={(e) => setInvPass(e.target.value)} placeholder="Temp Password" className="rounded-btn border border-border-default px-2.5 py-1.5" />
              <div className="flex gap-1.5">
                <select value={invRole} onChange={(e) => setInvRole(e.target.value as Role)} className="flex-1 rounded-btn border border-border-default bg-surface px-2 py-1.5">
                  <option value="capture_manager">Capture Manager</option>
                  <option value="proposal_lead">Proposal Lead</option>
                  <option value="approver">Approver</option>
                  <option value="admin">Admin</option>
                </select>
                <Button type="submit" variant="primary">Invite</Button>
              </div>
            </form>
          )}
        </SurfaceCard>

        <SurfaceCard className="space-y-3">
          <div className="bb-label-uppercase text-ink-muted">Configurable Compliance Rules ({rules.length})</div>
          {activeRole === "admin" && (
            <Button
              variant="outline"
              onClick={async () => {
                await apiOnboarding.upsertComplianceRule(wsId, {
                  rule_code: "MIN_ANNUAL_TURNOVER_USD",
                  rule_name: "Minimum Annual Turnover ($1M)",
                  category: "financial",
                  is_enabled: true,
                  severity: "warn",
                  config_json: { min_usd: 1000000 },
                });
                await onReload();
              }}
            >
              Enable $1M Minimum Turnover Policy
            </Button>
          )}
          {rules.map((r) => (
            <div key={r.id} className="flex items-center justify-between border-b border-border-subtle py-1.5">
              <span>{r.rule_name}</span>
              <Badge tone={r.is_enabled ? "green" : "neutral"}>{r.severity}</Badge>
            </div>
          ))}
        </SurfaceCard>
      </div>

      <SurfaceCard className="space-y-2">
        <div className="bb-label-uppercase text-ink-muted">Immutable SHA-256 Audit Trail ({auditLogs.length})</div>
        <div className="max-h-64 overflow-y-auto space-y-1">
          {auditLogs.slice(0, 20).map((a) => (
            <div key={a.id} className="flex items-center justify-between gap-2 border-b border-border-subtle py-1 text-[11px]">
              <span>
                <strong>{a.action}</strong> · {a.entity_type} · <span className="font-mono text-ink-muted">{a.named_rule}</span>
              </span>
              <span className="font-mono text-ink-muted">{a.record_sha256.slice(0, 14)}</span>
            </div>
          ))}
        </div>
      </SurfaceCard>
    </div>
  );
}
