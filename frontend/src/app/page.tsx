"use client";

import React, { useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { apiSources } from "@/lib/api";
import { AuthView } from "@/components/auth/AuthView";
import { AppShell, type NavView } from "@/components/layout/AppShell";
import { LoadingState } from "@/components/ui/Primitives";
import { CompanyVaultView } from "@/components/stages/CompanyVaultView";
import { SourceHealthView } from "@/components/stages/SourceHealthView";
import { RankedFeedView } from "@/components/stages/RankedFeedView";
import { QualificationView } from "@/components/stages/QualificationView";
import { SolutionPrepView } from "@/components/stages/SolutionPrepView";
import { ProposalStudioView } from "@/components/stages/ProposalStudioView";
import { PostSubmissionView } from "@/components/stages/PostSubmissionView";
import { AuditPrismView } from "@/components/stages/AuditPrismView";

export default function BidBaseWorkbenchPage() {
  const { user, loading, activeWorkspaceId } = useAuth();
  const [activeView, setActiveView] = useState<NavView>("feed");
  const [selectedOpportunityId, setSelectedOpportunityId] = useState<string | null>(null);
  const [selectedPursuitId, setSelectedPursuitId] = useState<string | null>(null);
  const [lastSyncAt, setLastSyncAt] = useState<string | null>(null);

  useEffect(() => {
    if (!activeWorkspaceId) {
      setLastSyncAt(null);
      return;
    }
    let cancelled = false;
    apiSources
      .getHealth(activeWorkspaceId)
      .then((health) => {
        if (!cancelled) setLastSyncAt(health.last_sync_timestamp);
      })
      .catch(() => {
        if (!cancelled) setLastSyncAt(null);
      });
    return () => {
      cancelled = true;
    };
  }, [activeWorkspaceId]);

  if (loading) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center p-6">
        <LoadingState label="Initializing Bid Base Workbench..." />
      </div>
    );
  }

  if (!user) {
    return <AuthView />;
  }

  return (
    <AppShell activeView={activeView} onNavigate={setActiveView} lastSyncAt={lastSyncAt}>
      {activeView === "feed" && (
        <RankedFeedView
          onInspectOpportunity={(oppId) => {
            setSelectedOpportunityId(oppId);
            setActiveView("qualification");
          }}
          onGoToCompany={() => setActiveView("company")}
          onGoToSources={() => setActiveView("sources")}
        />
      )}

      {activeView === "sources" && <SourceHealthView />}

      {activeView === "company" && <CompanyVaultView />}

      {activeView === "qualification" && (
        <QualificationView
          selectedOpportunityId={selectedOpportunityId}
          onSelectOpportunity={setSelectedOpportunityId}
          onProceedToSolution={(pursuitId) => {
            setSelectedPursuitId(pursuitId);
            setActiveView("solution");
          }}
        />
      )}

      {activeView === "solution" && (
        <SolutionPrepView
          selectedPursuitId={selectedPursuitId}
          onSelectPursuit={setSelectedPursuitId}
          onProceedToProposal={(pursuitId) => {
            setSelectedPursuitId(pursuitId);
            setActiveView("proposal");
          }}
        />
      )}

      {activeView === "proposal" && (
        <ProposalStudioView
          selectedPursuitId={selectedPursuitId}
          onSelectPursuit={setSelectedPursuitId}
          onProceedToPostSubmission={(pursuitId) => {
            setSelectedPursuitId(pursuitId);
            setActiveView("post_submission");
          }}
        />
      )}

      {activeView === "post_submission" && (
        <PostSubmissionView
          selectedPursuitId={selectedPursuitId}
          onSelectPursuit={setSelectedPursuitId}
        />
      )}

      {activeView === "audit" && <AuditPrismView />}
    </AppShell>
  );
}
