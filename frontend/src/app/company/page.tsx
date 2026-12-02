"use client";

import React from "react";
import { useAuth } from "@/context/AuthContext";
import { AuthView } from "@/components/auth/AuthView";
import { CompanyVaultView } from "@/components/stages/CompanyVaultView";
import { AppShell } from "@/components/layout/AppShell";
import { LoadingState } from "@/components/ui/Primitives";

export default function CompanyDashboardPage() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center p-6">
        <LoadingState label="Loading Company Intelligence Dashboard..." />
      </div>
    );
  }
  if (!user) return <AuthView />;
  return (
    <AppShell activeView="company" onNavigate={() => {}} lastSyncAt={null}>
      <CompanyVaultView />
    </AppShell>
  );
}
