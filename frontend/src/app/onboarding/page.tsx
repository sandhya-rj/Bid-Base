"use client";

import React from "react";
import { useAuth } from "@/context/AuthContext";
import { AuthView } from "@/components/auth/AuthView";
import { OnboardingWizard } from "@/components/onboarding/OnboardingWizard";
import { LoadingState } from "@/components/ui/Primitives";

export default function OnboardingPage() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center p-6">
        <LoadingState label="Initializing Enterprise Onboarding..." />
      </div>
    );
  }
  if (!user) return <AuthView />;
  return <OnboardingWizard />;
}
