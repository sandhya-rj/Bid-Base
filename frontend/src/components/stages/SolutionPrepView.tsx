"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Calculator, Layers, Plus, Trash2 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiMatches, apiSolution } from "@/lib/api";
import type { Pursuit, SolutionPlan, SolutionRequirement, WbsItem } from "@/lib/types";
import {
  Badge,
  Button,
  EmptyState,
  KpiTile,
  LoadingState,
  SectionHeader,
  SurfaceCard,
} from "@/components/ui/Primitives";

interface LaborLineForm {
  role: string;
  hours: string;
  hourly_rate_usd: string;
  is_subcontractor: boolean;
}

interface DirectCostForm {
  category: string;
  description: string;
  amount_usd: string;
}

export function SolutionPrepView({
  selectedPursuitId,
  onSelectPursuit,
  onProceedToProposal,
}: {
  selectedPursuitId: string | null;
  onSelectPursuit: (pursuitId: string) => void;
  onProceedToProposal: (pursuitId: string) => void;
}) {
  const { activeWorkspaceId } = useAuth();
  const [pursuits, setPursuits] = useState<Pursuit[]>([]);
  const [reqs, setReqs] = useState<SolutionRequirement[]>([]);
  const [plan, setPlan] = useState<SolutionPlan | null>(null);
  const [loading, setLoading] = useState(true);
  const [decomposing, setDecomposing] = useState(false);
  const [savingPlan, setSavingPlan] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // WBS & exact Decimal costing form state (strings only — never float)
  const [wbsItems, setWbsItems] = useState<WbsItem[]>([
    {
      wbs_code: "1.1",
      title: "Program Management & Compliance Governance",
      milestone: "Month 1",
      owner: "Program Manager",
      estimated_hours: "160",
    },
    {
      wbs_code: "1.2",
      title: "Technical Delivery & Integration",
      milestone: "Month 3",
      owner: "Lead Architect",
      estimated_hours: "480",
    },
  ]);

  const [laborLines, setLaborLines] = useState<LaborLineForm[]>([
    { role: "Program Manager", hours: "160", hourly_rate_usd: "145.00", is_subcontractor: false },
    { role: "Senior Cloud Engineer", hours: "480", hourly_rate_usd: "165.00", is_subcontractor: false },
  ]);

  const [directCosts, setDirectCosts] = useState<DirectCostForm[]>([
    { category: "infrastructure", description: "FedRAMP Cloud Hosting & Tooling", amount_usd: "4500.00" },
  ]);

  const [fringePct, setFringePct] = useState("28.00");
  const [overheadPct, setOverheadPct] = useState("15.00");
  const [gaPct, setGaPct] = useState("10.00");
  const [contingencyPct, setContingencyPct] = useState("5.00");
  const [targetMarginPct, setTargetMarginPct] = useState("12.00");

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

  const loadSolutionData = useCallback(async () => {
    if (!activeWorkspaceId || !activePursuitId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const reqList = await apiSolution.listRequirements(activeWorkspaceId, activePursuitId);
      setReqs(reqList);
      try {
        const existingPlan = await apiSolution.getPlan(activeWorkspaceId, activePursuitId);
        setPlan(existingPlan);
        if (existingPlan.wbs_items_json?.length) {
          setWbsItems(existingPlan.wbs_items_json);
        }
        const ci = existingPlan.cost_input_json as Record<string, unknown>;
        if (Array.isArray(ci?.labor_lines) && ci.labor_lines.length > 0) {
          setLaborLines(
            ci.labor_lines.map((l: Record<string, unknown>) => ({
              role: String(l.role ?? ""),
              hours: String(l.hours ?? "0"),
              hourly_rate_usd: String(l.hourly_rate_usd ?? "0.00"),
              is_subcontractor: Boolean(l.is_subcontractor),
            }))
          );
        }
        if (Array.isArray(ci?.direct_costs)) {
          setDirectCosts(
            ci.direct_costs.map((d: Record<string, unknown>) => ({
              category: String(d.category ?? "odc"),
              description: String(d.description ?? ""),
              amount_usd: String(d.amount_usd ?? "0.00"),
            }))
          );
        }
        if (ci?.fringe_rate_pct != null) setFringePct(String(ci.fringe_rate_pct));
        if (ci?.overhead_rate_pct != null) setOverheadPct(String(ci.overhead_rate_pct));
        if (ci?.ga_rate_pct != null) setGaPct(String(ci.ga_rate_pct));
        if (ci?.contingency_pct != null) setContingencyPct(String(ci.contingency_pct));
        if (ci?.target_margin_pct != null) setTargetMarginPct(String(ci.target_margin_pct));
      } catch {
        setPlan(null);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load solution data");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId, activePursuitId]);

  useEffect(() => {
    void loadPursuits();
  }, [loadPursuits]);

  useEffect(() => {
    void loadSolutionData();
  }, [loadSolutionData]);

  async function handleDecompose() {
    if (!activeWorkspaceId || !activePursuitId) return;
    setDecomposing(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiSolution.decompose(activeWorkspaceId, activePursuitId);
      setReqs(created);
      setNotice(`Decomposed ${created.length} requirements from solicitation clauses.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to decompose requirements");
    } finally {
      setDecomposing(false);
    }
  }

  async function handleUpdateReq(
    reqId: string,
    patch: Partial<{ mapping_strategy: string; compliance_status: string; notes: string }>
  ) {
    if (!activeWorkspaceId || !activePursuitId) return;
    try {
      const updated = await apiSolution.updateRequirement(
        activeWorkspaceId,
        activePursuitId,
        reqId,
        patch
      );
      setReqs((prev) => prev.map((r) => (r.id === reqId ? updated : r)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update requirement");
    }
  }

  async function handleSavePlan(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspaceId || !activePursuitId) return;
    setSavingPlan(true);
    setError(null);
    setNotice(null);
    try {
      const saved = await apiSolution.upsertPlan(activeWorkspaceId, activePursuitId, {
        wbs_items: wbsItems,
        staffing: laborLines,
        cost_model: {
          labor_lines: laborLines,
          direct_costs: directCosts,
          fringe_rate_pct: fringePct,
          overhead_rate_pct: overheadPct,
          ga_rate_pct: gaPct,
          contingency_pct: contingencyPct,
          target_margin_pct: targetMarginPct,
        },
      });
      setPlan(saved);
      setNotice("Solution Plan & exact Decimal cost rollup saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save solution plan");
    } finally {
      setSavingPlan(false);
    }
  }

  if (loading) return <LoadingState label="Loading Stage 5 Solution Prep..." />;

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Stage 5 · Solution Prep & Exact Decimal Costing"
        subtitle="Decompose solicitation requirements, map delivery strategies, build WBS, and compute FAR-compliant Decimal pricing."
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
                    Pursuit {p.id.slice(0, 8)} · {p.stage} ({p.go_no_go_decision ?? "pending"})
                  </option>
                ))}
              </select>
            )}
            <Button
              data-testid="decompose-btn"
              onClick={handleDecompose}
              disabled={!activePursuitId || decomposing}
            >
              <Layers className="h-3.5 w-3.5" />
              {decomposing ? "Decomposing..." : "Decompose Requirements"}
            </Button>
            {activePursuitId && (
              <Button variant="secondary" onClick={() => onProceedToProposal(activePursuitId)}>
                Proceed to Proposal Studio →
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
          description="Bookmark or qualify an opportunity in Stage 3–4 first to unlock Solution Prep."
        />
      ) : (
        <>
          {plan && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <KpiTile label="Total Cost (USD)" value={`$${plan.total_cost_usd}`} />
              <KpiTile label="Target Price (USD)" value={`$${plan.target_price_usd}`} />
              <KpiTile label="Actual Margin" value={`${plan.actual_margin_pct}%`} />
              <KpiTile
                label="FAR 52.219-14 (≤50% Sub)"
                value={plan.far_52_219_14_compliant ? "COMPLIANT" : "NON-COMPLIANT"}
              />
            </div>
          )}

          {/* Requirement Decomposition Matrix */}
          <SurfaceCard>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-ink-primary">
                Decomposed Solicitation Requirements ({reqs.length})
              </h2>
            </div>
            {reqs.length === 0 ? (
              <p className="text-xs text-ink-muted">
                Click &ldquo;Decompose Requirements&rdquo; to extract clause-level requirements.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border-hairline text-ink-muted">
                      <th className="py-2 pr-3 font-medium">Code</th>
                      <th className="py-2 pr-3 font-medium">Requirement</th>
                      <th className="py-2 pr-3 font-medium">Strategy</th>
                      <th className="py-2 pr-3 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-hairline">
                    {reqs.map((r) => (
                      <tr key={r.id}>
                        <td className="py-2.5 pr-3 font-mono text-ink-primary whitespace-nowrap">
                          {r.req_code}
                          {r.mandatory && (
                            <Badge tone="warning" className="ml-1.5">
                              M
                            </Badge>
                          )}
                        </td>
                        <td className="py-2.5 pr-3 text-ink-secondary">
                          <div className="font-medium text-ink-primary">{r.requirement_text}</div>
                          <div className="text-[11px] text-ink-muted">
                            {r.category} · {r.source_clause_ref}
                          </div>
                        </td>
                        <td className="py-2.5 pr-3">
                          <select
                            value={r.mapping_strategy}
                            onChange={(e) =>
                              handleUpdateReq(r.id, { mapping_strategy: e.target.value })
                            }
                            className="rounded border border-border-hairline bg-surface px-2 py-1 text-xs"
                          >
                            <option value="existing_capability">existing_capability</option>
                            <option value="new_build">new_build</option>
                            <option value="partner">partner</option>
                          </select>
                        </td>
                        <td className="py-2.5 pr-3">
                          <select
                            value={r.compliance_status}
                            onChange={(e) =>
                              handleUpdateReq(r.id, { compliance_status: e.target.value })
                            }
                            className="rounded border border-border-hairline bg-surface px-2 py-1 text-xs"
                          >
                            <option value="COMPLIANT">COMPLIANT</option>
                            <option value="PARTIAL">PARTIAL</option>
                            <option value="GAP">GAP</option>
                            <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
                          </select>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </SurfaceCard>

          {/* WBS + Exact Decimal Costing Form */}
          <form onSubmit={handleSavePlan} className="space-y-6">
            <SurfaceCard>
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink-primary">
                  Work Breakdown Structure (WBS)
                </h2>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    setWbsItems((prev) => [
                      ...prev,
                      {
                        wbs_code: `1.${prev.length + 1}`,
                        title: "New Work Package",
                        milestone: "Month 4",
                        owner: "Delivery Lead",
                        estimated_hours: "80",
                      },
                    ])
                  }
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add WBS Item
                </Button>
              </div>
              <div className="space-y-2">
                {wbsItems.map((item, idx) => (
                  <div key={idx} className="grid grid-cols-1 gap-2 sm:grid-cols-12 items-center">
                    <input
                      value={item.wbs_code}
                      onChange={(e) =>
                        setWbsItems((prev) =>
                          prev.map((x, i) => (i === idx ? { ...x, wbs_code: e.target.value } : x))
                        )
                      }
                      placeholder="1.1"
                      className="sm:col-span-2 rounded border border-border-hairline px-2 py-1.5 text-xs font-mono"
                    />
                    <input
                      value={item.title}
                      onChange={(e) =>
                        setWbsItems((prev) =>
                          prev.map((x, i) => (i === idx ? { ...x, title: e.target.value } : x))
                        )
                      }
                      placeholder="Work package title"
                      className="sm:col-span-4 rounded border border-border-hairline px-2 py-1.5 text-xs"
                    />
                    <input
                      value={item.milestone}
                      onChange={(e) =>
                        setWbsItems((prev) =>
                          prev.map((x, i) => (i === idx ? { ...x, milestone: e.target.value } : x))
                        )
                      }
                      placeholder="Milestone"
                      className="sm:col-span-2 rounded border border-border-hairline px-2 py-1.5 text-xs"
                    />
                    <input
                      value={item.owner}
                      onChange={(e) =>
                        setWbsItems((prev) =>
                          prev.map((x, i) => (i === idx ? { ...x, owner: e.target.value } : x))
                        )
                      }
                      placeholder="Owner"
                      className="sm:col-span-2 rounded border border-border-hairline px-2 py-1.5 text-xs"
                    />
                    <input
                      value={item.estimated_hours}
                      onChange={(e) =>
                        setWbsItems((prev) =>
                          prev.map((x, i) =>
                            i === idx ? { ...x, estimated_hours: e.target.value } : x
                          )
                        )
                      }
                      placeholder="Hours"
                      className="sm:col-span-1 rounded border border-border-hairline px-2 py-1.5 text-xs font-mono"
                    />
                    <button
                      type="button"
                      onClick={() => setWbsItems((prev) => prev.filter((_, i) => i !== idx))}
                      className="sm:col-span-1 text-ink-muted hover:text-red-600 flex justify-center"
                      aria-label="Remove WBS item"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </SurfaceCard>

            <SurfaceCard>
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-ink-primary">
                    Exact Decimal Costing &amp; Indirect Rates
                  </h2>
                  <p className="text-[11px] text-ink-muted">
                    All monetary and percentage inputs are transmitted as exact Decimal strings.
                  </p>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    setLaborLines((prev) => [
                      ...prev,
                      {
                        role: "Systems Engineer",
                        hours: "120",
                        hourly_rate_usd: "135.00",
                        is_subcontractor: false,
                      },
                    ])
                  }
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add Labor Line
                </Button>
              </div>

              <div className="space-y-2 mb-4">
                {laborLines.map((line, idx) => (
                  <div key={idx} className="grid grid-cols-1 gap-2 sm:grid-cols-12 items-center">
                    <input
                      value={line.role}
                      onChange={(e) =>
                        setLaborLines((prev) =>
                          prev.map((x, i) => (i === idx ? { ...x, role: e.target.value } : x))
                        )
                      }
                      placeholder="Role"
                      className="sm:col-span-4 rounded border border-border-hairline px-2 py-1.5 text-xs"
                    />
                    <input
                      value={line.hours}
                      onChange={(e) =>
                        setLaborLines((prev) =>
                          prev.map((x, i) => (i === idx ? { ...x, hours: e.target.value } : x))
                        )
                      }
                      placeholder="Hours"
                      className="sm:col-span-2 rounded border border-border-hairline px-2 py-1.5 text-xs font-mono"
                    />
                    <input
                      value={line.hourly_rate_usd}
                      onChange={(e) =>
                        setLaborLines((prev) =>
                          prev.map((x, i) =>
                            i === idx ? { ...x, hourly_rate_usd: e.target.value } : x
                          )
                        )
                      }
                      placeholder="Rate USD"
                      className="sm:col-span-3 rounded border border-border-hairline px-2 py-1.5 text-xs font-mono"
                    />
                    <label className="sm:col-span-2 flex items-center gap-1.5 text-xs text-ink-secondary">
                      <input
                        type="checkbox"
                        checked={line.is_subcontractor}
                        onChange={(e) =>
                          setLaborLines((prev) =>
                            prev.map((x, i) =>
                              i === idx ? { ...x, is_subcontractor: e.target.checked } : x
                            )
                          )
                        }
                      />
                      Subcontractor
                    </label>
                    <button
                      type="button"
                      onClick={() => setLaborLines((prev) => prev.filter((_, i) => i !== idx))}
                      className="sm:col-span-1 text-ink-muted hover:text-red-600 flex justify-center"
                      aria-label="Remove labor line"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 border-t border-border-hairline pt-4">
                <label className="text-xs">
                  <span className="text-ink-muted block mb-1">Fringe %</span>
                  <input
                    value={fringePct}
                    onChange={(e) => setFringePct(e.target.value)}
                    className="w-full rounded border border-border-hairline px-2 py-1.5 text-xs font-mono"
                  />
                </label>
                <label className="text-xs">
                  <span className="text-ink-muted block mb-1">Overhead %</span>
                  <input
                    value={overheadPct}
                    onChange={(e) => setOverheadPct(e.target.value)}
                    className="w-full rounded border border-border-hairline px-2 py-1.5 text-xs font-mono"
                  />
                </label>
                <label className="text-xs">
                  <span className="text-ink-muted block mb-1">G&amp;A %</span>
                  <input
                    value={gaPct}
                    onChange={(e) => setGaPct(e.target.value)}
                    className="w-full rounded border border-border-hairline px-2 py-1.5 text-xs font-mono"
                  />
                </label>
                <label className="text-xs">
                  <span className="text-ink-muted block mb-1">Contingency %</span>
                  <input
                    value={contingencyPct}
                    onChange={(e) => setContingencyPct(e.target.value)}
                    className="w-full rounded border border-border-hairline px-2 py-1.5 text-xs font-mono"
                  />
                </label>
                <label className="text-xs">
                  <span className="text-ink-muted block mb-1">Target Margin %</span>
                  <input
                    value={targetMarginPct}
                    onChange={(e) => setTargetMarginPct(e.target.value)}
                    className="w-full rounded border border-border-hairline px-2 py-1.5 text-xs font-mono"
                  />
                </label>
              </div>

              <div className="mt-4 flex justify-end">
                <Button type="submit" data-testid="save-plan-btn" disabled={savingPlan}>
                  <Calculator className="h-3.5 w-3.5" />
                  {savingPlan ? "Computing & Saving..." : "Save Plan & Compute Cost Rollup"}
                </Button>
              </div>
            </SurfaceCard>
          </form>
        </>
      )}
    </div>
  );
}
