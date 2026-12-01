"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Award, CheckCircle2, ClipboardCheck, Plus } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiMatches, apiPostSubmission } from "@/lib/api";
import type {
  ContractDeliverable,
  PostSubmissionEvent,
  Pursuit,
  SubmissionReceipt,
} from "@/lib/types";
import {
  Badge,
  Button,
  EmptyState,
  LoadingState,
  SectionHeader,
  SurfaceCard,
} from "@/components/ui/Primitives";

export function PostSubmissionView({
  selectedPursuitId,
  onSelectPursuit,
}: {
  selectedPursuitId: string | null;
  onSelectPursuit: (pursuitId: string) => void;
}) {
  const { activeWorkspaceId } = useAuth();
  const [pursuits, setPursuits] = useState<Pursuit[]>([]);
  const [receipts, setReceipts] = useState<SubmissionReceipt[]>([]);
  const [events, setEvents] = useState<PostSubmissionEvent[]>([]);
  const [deliverables, setDeliverables] = useState<ContractDeliverable[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Receipt form
  const [portalName, setPortalName] = useState("SAM.gov");
  const [confirmationNo, setConfirmationNo] = useState("");
  const [receiptNotes, setReceiptNotes] = useState("");

  // Event form
  const [eventType, setEventType] = useState("clarification");
  const [eventTitle, setEventTitle] = useState("");
  const [eventDetails, setEventDetails] = useState("");

  // Deliverable form
  const [delivTitle, setDelivTitle] = useState("");
  const [milestoneCode, setMilestoneCode] = useState("M-01");
  const [delivValue, setDelivValue] = useState("25000.00");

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

  const loadPostSubmission = useCallback(async () => {
    if (!activeWorkspaceId || !activePursuitId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [r, e, d] = await Promise.all([
        apiPostSubmission.listReceipts(activeWorkspaceId, activePursuitId),
        apiPostSubmission.listEvents(activeWorkspaceId, activePursuitId),
        apiPostSubmission.listDeliverables(activeWorkspaceId, activePursuitId),
      ]);
      setReceipts(r);
      setEvents(e);
      setDeliverables(d);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load post-submission data");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId, activePursuitId]);

  useEffect(() => {
    void loadPursuits();
  }, [loadPursuits]);

  useEffect(() => {
    void loadPostSubmission();
  }, [loadPostSubmission]);

  async function handleLogReceipt(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspaceId || !activePursuitId || !confirmationNo.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiPostSubmission.logReceipt(activeWorkspaceId, activePursuitId, {
        portal_name: portalName,
        confirmation_number: confirmationNo.trim(),
        notes: receiptNotes.trim(),
      });
      setReceipts((prev) => [created, ...prev]);
      setConfirmationNo("");
      setReceiptNotes("");
      setNotice(`Logged manual submission receipt (${created.confirmation_number}).`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to log receipt");
    }
  }

  async function handleCreateEvent(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspaceId || !activePursuitId || !eventTitle.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiPostSubmission.createEvent(activeWorkspaceId, activePursuitId, {
        event_type: eventType,
        title: eventTitle.trim(),
        details: eventDetails.trim(),
      });
      setEvents((prev) => [created, ...prev]);
      setEventTitle("");
      setEventDetails("");
      setNotice(`Recorded post-submission event (${created.event_type}).`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to log event");
    }
  }

  async function handleCreateDeliverable(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspaceId || !activePursuitId || !delivTitle.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const created = await apiPostSubmission.createDeliverable(activeWorkspaceId, activePursuitId, {
        title: delivTitle.trim(),
        milestone_code: milestoneCode.trim() || "M-01",
        deliverable_value_usd: delivValue.trim() || null,
      });
      setDeliverables((prev) => [...prev, created]);
      setDelivTitle("");
      setNotice(`Added contract deliverable "${created.title}".`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create deliverable");
    }
  }

  async function handleUpdateDeliverable(delivId: string, status: string) {
    if (!activeWorkspaceId || !activePursuitId) return;
    setError(null);
    try {
      const updated = await apiPostSubmission.updateDeliverable(
        activeWorkspaceId,
        activePursuitId,
        delivId,
        status
      );
      setDeliverables((prev) => prev.map((d) => (d.id === delivId ? updated : d)));
      if (updated.fed_back_to_kg) {
        setNotice(`Deliverable "${updated.title}" accepted and fed back into Company Knowledge Graph.`);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update deliverable");
    }
  }

  if (loading) return <LoadingState label="Loading Stage 8 Post-Submission Tracking..." />;

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Stage 8 · Post-Submission Tracking & Deliverables KG Feedback"
        subtitle="Log manual government portal submission receipts, track clarifications/awards, and feed accepted deliverables back into the Company Knowledge Graph."
        actions={
          pursuits.length > 0 ? (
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
          ) : undefined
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
          description="Approve & lock a proposal in Stage 6–7 first to track post-submission outcomes."
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Manual Submission Receipt Logger */}
          <SurfaceCard className="space-y-4">
            <div className="flex items-center gap-2">
              <ClipboardCheck className="h-4 w-4 text-accent-blue" />
              <h2 className="text-sm font-semibold text-ink-primary">
                Manual Portal Submission Receipt
              </h2>
            </div>
            <form onSubmit={handleLogReceipt} className="space-y-2.5 text-xs">
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <input
                  value={portalName}
                  onChange={(e) => setPortalName(e.target.value)}
                  placeholder="Portal (e.g. SAM.gov)"
                  className="rounded border border-border-hairline px-2.5 py-1.5"
                />
                <input
                  value={confirmationNo}
                  onChange={(e) => setConfirmationNo(e.target.value)}
                  placeholder="Confirmation # (e.g. SAM-2026-9918)"
                  required
                  className="rounded border border-border-hairline px-2.5 py-1.5 font-mono"
                />
              </div>
              <input
                value={receiptNotes}
                onChange={(e) => setReceiptNotes(e.target.value)}
                placeholder="Submission notes (submitted manually by human officer)"
                className="w-full rounded border border-border-hairline px-2.5 py-1.5"
              />
              <Button type="submit" size="sm" data-testid="log-receipt-btn">
                Log Manual Submission Receipt
              </Button>
            </form>

            {receipts.length > 0 && (
              <div className="space-y-2 pt-2 border-t border-border-hairline">
                {receipts.map((r) => (
                  <div
                    key={r.id}
                    className="rounded-lg border border-border-hairline p-2.5 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-ink-primary">{r.portal_name}</span>
                      <Badge tone="success">{r.confirmation_number}</Badge>
                    </div>
                    <div className="font-mono text-[11px] text-ink-muted break-all">
                      bundle_sha256: {r.bundle_sha256}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </SurfaceCard>

          {/* Post-Submission Events */}
          <SurfaceCard className="space-y-4">
            <div className="flex items-center gap-2">
              <Award className="h-4 w-4 text-accent-blue" />
              <h2 className="text-sm font-semibold text-ink-primary">
                Clarifications, Amendments &amp; Award Events
              </h2>
            </div>
            <form onSubmit={handleCreateEvent} className="space-y-2.5 text-xs">
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                <select
                  value={eventType}
                  onChange={(e) => setEventType(e.target.value)}
                  className="rounded border border-border-hairline px-2.5 py-1.5"
                >
                  <option value="clarification">clarification</option>
                  <option value="amendment">amendment</option>
                  <option value="award">award</option>
                  <option value="debrief">debrief</option>
                  <option value="rejection">rejection</option>
                </select>
                <input
                  value={eventTitle}
                  onChange={(e) => setEventTitle(e.target.value)}
                  placeholder="Event title"
                  required
                  className="sm:col-span-2 rounded border border-border-hairline px-2.5 py-1.5"
                />
              </div>
              <input
                value={eventDetails}
                onChange={(e) => setEventDetails(e.target.value)}
                placeholder="Details..."
                className="w-full rounded border border-border-hairline px-2.5 py-1.5"
              />
              <Button type="submit" size="sm" variant="secondary">
                <Plus className="h-3.5 w-3.5" />
                Record Event
              </Button>
            </form>

            {events.length > 0 && (
              <div className="space-y-2 pt-2 border-t border-border-hairline">
                {events.map((ev) => (
                  <div
                    key={ev.id}
                    className="rounded-lg border border-border-hairline p-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-ink-primary">{ev.title}</span>
                      <Badge tone={ev.event_type === "award" ? "success" : "info"}>
                        {ev.event_type}
                      </Badge>
                    </div>
                    {ev.details && <p className="text-ink-muted mt-1">{ev.details}</p>}
                  </div>
                ))}
              </div>
            )}
          </SurfaceCard>

          {/* Contract Deliverables & KG Feedback */}
          <SurfaceCard className="lg:col-span-2 space-y-4">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              <h2 className="text-sm font-semibold text-ink-primary">
                Contract Deliverables &amp; Past-Performance KG Feedback
              </h2>
            </div>

            <form
              onSubmit={handleCreateDeliverable}
              className="grid grid-cols-1 gap-2 sm:grid-cols-12 text-xs"
            >
              <input
                value={delivTitle}
                onChange={(e) => setDelivTitle(e.target.value)}
                placeholder="Deliverable title (e.g. Zero-Trust ATO Package)"
                required
                className="sm:col-span-5 rounded border border-border-hairline px-2.5 py-1.5"
              />
              <input
                value={milestoneCode}
                onChange={(e) => setMilestoneCode(e.target.value)}
                placeholder="M-01"
                className="sm:col-span-2 rounded border border-border-hairline px-2.5 py-1.5 font-mono"
              />
              <input
                value={delivValue}
                onChange={(e) => setDelivValue(e.target.value)}
                placeholder="Value USD"
                className="sm:col-span-3 rounded border border-border-hairline px-2.5 py-1.5 font-mono"
              />
              <Button type="submit" size="sm" className="sm:col-span-2">
                Add Deliverable
              </Button>
            </form>

            {deliverables.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-border-hairline text-ink-muted">
                      <th className="py-2 pr-3 font-medium">Milestone</th>
                      <th className="py-2 pr-3 font-medium">Deliverable</th>
                      <th className="py-2 pr-3 font-medium">Value USD</th>
                      <th className="py-2 pr-3 font-medium">Status</th>
                      <th className="py-2 font-medium">KG Feedback</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-hairline">
                    {deliverables.map((d) => (
                      <tr key={d.id}>
                        <td className="py-2 pr-3 font-mono">{d.milestone_code}</td>
                        <td className="py-2 pr-3 font-medium text-ink-primary">{d.title}</td>
                        <td className="py-2 pr-3 font-mono">
                          {d.deliverable_value_usd ? `$${d.deliverable_value_usd}` : "—"}
                        </td>
                        <td className="py-2 pr-3">
                          <select
                            value={d.status}
                            onChange={(e) => handleUpdateDeliverable(d.id, e.target.value)}
                            className="rounded border border-border-hairline bg-surface px-2 py-1 text-xs"
                          >
                            <option value="planned">planned</option>
                            <option value="in_progress">in_progress</option>
                            <option value="delivered">delivered</option>
                            <option value="accepted">accepted</option>
                          </select>
                        </td>
                        <td className="py-2">
                          {d.fed_back_to_kg ? (
                            <Badge tone="success">FED TO KG</Badge>
                          ) : (
                            <Badge tone="neutral">Pending acceptance</Badge>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </SurfaceCard>
        </div>
      )}
    </div>
  );
}
