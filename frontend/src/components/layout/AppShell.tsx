"use client";

import React from "react";
import Link from "next/link";
import { clsx } from "clsx";
import {
  Activity,
  Building2,
  CheckSquare,
  Compass,
  FileCheck2,
  Layers,
  LogOut,
  Network,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Badge, BidBaseLogo, Button } from "@/components/ui/Primitives";

export type NavView =
  | "feed"
  | "sources"
  | "company"
  | "qualification"
  | "solution"
  | "proposal"
  | "post_submission"
  | "audit";

const NAV_GROUPS: Array<{
  label: string;
  items: Array<{ id: NavView; label: string; icon: React.ComponentType<{ className?: string }> }>;
}> = [
  {
    label: "Intelligence",
    items: [
      { id: "feed", label: "Ranked Feed", icon: Compass },
      { id: "sources", label: "SAM.gov Health", icon: Activity },
    ],
  },
  {
    label: "Organization",
    items: [{ id: "company", label: "Company Vault & Graph", icon: Building2 }],
  },
  {
    label: "Capture & Prep",
    items: [
      { id: "qualification", label: "Qualification & Go/No-Go", icon: CheckSquare },
      { id: "solution", label: "Solution Prep & Costing", icon: Layers },
    ],
  },
  {
    label: "Submission & Audit",
    items: [
      { id: "proposal", label: "Proposal Studio & Lock", icon: FileCheck2 },
      { id: "post_submission", label: "Post-Submission", icon: Send },
      { id: "audit", label: "Audit Trail & PRISM", icon: ShieldCheck },
    ],
  },
];

const VIEW_TITLES: Record<NavView, string> = {
  feed: "Ranked Opportunity Feed",
  sources: "SAM.gov Source Health",
  company: "Company Vault & Knowledge Graph",
  qualification: "Qualification & Go/No-Go",
  solution: "Solution Prep & Costing",
  proposal: "Proposal Studio & Approval",
  post_submission: "Post-Submission & Delivery",
  audit: "Audit Trail & PRISM State",
};

export function AppShell({
  activeView,
  onNavigate,
  lastSyncAt,
  children,
}: {
  activeView: NavView;
  onNavigate: (view: NavView) => void;
  lastSyncAt: string | null;
  children: React.ReactNode;
}) {
  const { user, activeWorkspace, activeRole, switchWorkspace, logout } =
    useAuth();

  return (
    <div className="min-h-screen flex bg-canvas text-ink-primary">
      {/* Compact 240px Left Sidebar */}
      <aside className="w-[240px] shrink-0 border-r border-border-default bg-sidebar flex flex-col justify-between">
        <div>
          <div className="h-[60px] px-5 flex items-center border-b border-border-default">
            <BidBaseLogo />
          </div>

          <nav className="p-4 space-y-6" aria-label="Primary Navigation">
            {NAV_GROUPS.map((group) => (
              <div key={group.label}>
                <div className="bb-label-uppercase px-2.5 text-ink-muted">
                  {group.label}
                </div>
                <div className="mt-2 space-y-1">
                  {group.items.map((item) => {
                    const Icon = item.icon;
                    const active = activeView === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        data-testid={`nav-${item.id}`}
                        onClick={() => onNavigate(item.id)}
                        className={clsx(
                          "w-full flex items-center gap-2.5 rounded-btn px-2.5 py-2 text-left text-[13px] font-medium transition-colors",
                          active
                            ? "bg-action-primary text-white"
                            : "text-ink-secondary hover:bg-surface hover:text-ink-primary"
                        )}
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                        <span className="truncate">{item.label}</span>
                      </button>
                    );
                  })}
                  {group.label === "Organization" ? (
                    <>
                      <Link
                        href="/onboarding"
                        data-testid="nav-onboarding"
                        className="w-full flex items-center gap-2.5 rounded-btn px-2.5 py-2 text-left text-[13px] font-medium text-ink-secondary hover:bg-surface hover:text-ink-primary transition-colors"
                      >
                        <Sparkles className="h-4 w-4 shrink-0" />
                        <span className="truncate">Guided Onboarding</span>
                      </Link>
                      <Link
                        href="/graph"
                        data-testid="nav-graph-alone"
                        className="w-full flex items-center gap-2.5 rounded-btn px-2.5 py-2 text-left text-[13px] font-medium text-ink-secondary hover:bg-surface hover:text-ink-primary transition-colors"
                      >
                        <Network className="h-4 w-4 shrink-0" />
                        <span className="truncate">Knowledge Graph</span>
                      </Link>
                    </>
                  ) : null}
                </div>
              </div>
            ))}
          </nav>
        </div>

        <div className="border-t border-border-default p-4 space-y-2">
          <div className="text-[11px] font-semibold text-ink-primary truncate">
            {user?.full_name}
          </div>
          <div className="text-[11px] text-ink-muted truncate">
            {user?.email}
          </div>
          <Button
            variant="outline"
            onClick={logout}
            data-testid="logout-btn"
            className="w-full mt-2"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </Button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* 60px Breadcrumb Topbar */}
        <header className="h-[60px] sticky top-0 z-30 border-b border-border-default bg-canvas/90 backdrop-blur-md px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2 text-xs text-ink-muted truncate">
            <span className="font-semibold text-ink-primary">Bid Base</span>
            <span>/</span>
            {user && user.workspaces.length > 1 ? (
              <select
                aria-label="Workspace selector"
                value={activeWorkspace?.workspace_id || ""}
                onChange={(e) => switchWorkspace(e.target.value)}
                className="rounded-btn border border-border-default bg-surface px-2 py-1 text-xs font-medium text-ink-primary"
              >
                {user.workspaces.map((ws) => (
                  <option key={ws.workspace_id} value={ws.workspace_id}>
                    {ws.workspace_name}
                  </option>
                ))}
              </select>
            ) : (
              <span className="font-medium text-ink-secondary">
                {activeWorkspace?.workspace_name || "Workspace"}
              </span>
            )}
            <span>/</span>
            <span className="font-semibold text-ink-primary truncate">
              {VIEW_TITLES[activeView]}
            </span>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            {activeRole ? <Badge tone="blue">{activeRole}</Badge> : null}
            <Badge tone={lastSyncAt ? "green" : "neutral"}>
              {lastSyncAt
                ? `Last Sync: ${new Date(lastSyncAt).toLocaleString()}`
                : "SAM.gov: Not Synced"}
            </Badge>
            <Button
              variant="primary"
              onClick={() => onNavigate("sources")}
              data-testid="topbar-sync-nav"
            >
              Sync SAM.gov
            </Button>
          </div>
        </header>

        <main className="flex-1 p-6 max-w-[1280px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
