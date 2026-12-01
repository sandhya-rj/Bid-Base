"use client";

import React, { useState } from "react";
import { ArrowRight, ShieldCheck } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { ApiError } from "@/lib/api";
import {
  Badge,
  BidBaseLogo,
  Button,
  SurfaceCard,
} from "@/components/ui/Primitives";

export function AuthView() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register({
          email,
          password,
          full_name: fullName,
          workspace_name: workspaceName,
        });
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Authentication failed."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex flex-col">
      <header className="h-[72px] border-b border-border-default bg-canvas/90 backdrop-blur-md px-8 flex items-center justify-between">
        <BidBaseLogo />
        <div className="flex items-center gap-3">
          <Button
            variant={mode === "login" ? "primary" : "outline"}
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            data-testid="auth-login-tab"
          >
            Login
          </Button>
          <Button
            variant={mode === "register" ? "primary" : "outline"}
            onClick={() => {
              setMode("register");
              setError(null);
            }}
            data-testid="auth-register-tab"
          >
            Start Workspace
          </Button>
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-8 py-12 grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
        {/* Left Editorial Hero */}
        <div className="lg:col-span-6 space-y-6">
          <div className="inline-flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.12em] text-ink-secondary">
            <ShieldCheck className="h-4 w-4 text-accent-orange" />
            Governed Agentic Procurement
          </div>
          <h1 className="font-serif text-5xl sm:text-6xl leading-[0.95] text-ink-primary">
            Bid smarter. Verify every clause.
          </h1>
          <p className="text-base text-ink-secondary max-w-lg leading-relaxed">
            Bid Base pairs hybrid semantic retrieval (BM25 + Dense + RRF + BAAI
            Reranker) with deterministic compliance rules, exact Decimal costing,
            and SHA-256 immutable audit trails.
          </p>

          <SurfaceCard dotted className="space-y-3 max-w-lg">
            <div className="flex items-center justify-between">
              <span className="bb-label-uppercase text-ink-muted">
                Blueprint 01 — 10-Layer Architecture
              </span>
              <Badge tone="green">Human-In-The-Loop</Badge>
            </div>
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-btn border border-border-default bg-surface p-2.5">
                <div className="font-bold text-ink-primary">PRISM State</div>
                <div className="text-ink-muted mt-0.5">
                  Source facts isolated from derived assessments
                </div>
              </div>
              <div className="rounded-btn border border-border-default bg-surface p-2.5">
                <div className="font-bold text-ink-primary">Convergence Guard</div>
                <div className="text-ink-muted mt-0.5">
                  &gt;0.70 Proceed / 0.50–0.70 Critique / &lt;0.50 Escalate
                </div>
              </div>
            </div>
          </SurfaceCard>
        </div>

        {/* Right Auth Form Card */}
        <div className="lg:col-span-6">
          <SurfaceCard className="p-8 shadow-modal max-w-md mx-auto w-full">
            <div className="bb-label-uppercase text-ink-muted">
              {mode === "login" ? "Workspace Sign In" : "Company Onboarding"}
            </div>
            <h2 className="mt-1 text-2xl font-bold text-ink-primary">
              {mode === "login"
                ? "Access your Bid Base workspace"
                : "Create enterprise workspace"}
            </h2>

            {error ? (
              <div className="mt-4 rounded-btn border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-xs font-medium text-[#B91C1C]">
                {error}
              </div>
            ) : null}

            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              {mode === "register" ? (
                <>
                  <div>
                    <label className="bb-label-uppercase block text-ink-secondary mb-1.5">
                      Full Name
                    </label>
                    <input
                      type="text"
                      required
                      data-testid="auth-fullname"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Alice Admin"
                      className="w-full rounded-btn border border-border-default bg-surface px-3.5 py-2.5 text-sm text-ink-primary focus:outline-none focus:border-ink-primary"
                    />
                  </div>
                  <div>
                    <label className="bb-label-uppercase block text-ink-secondary mb-1.5">
                      Company Workspace Name
                    </label>
                    <input
                      type="text"
                      required
                      data-testid="auth-workspace"
                      value={workspaceName}
                      onChange={(e) => setWorkspaceName(e.target.value)}
                      placeholder="Acme Federal Cloud LLC"
                      className="w-full rounded-btn border border-border-default bg-surface px-3.5 py-2.5 text-sm text-ink-primary focus:outline-none focus:border-ink-primary"
                    />
                  </div>
                </>
              ) : null}

              <div>
                <label className="bb-label-uppercase block text-ink-secondary mb-1.5">
                  Work Email
                </label>
                <input
                  type="email"
                  required
                  data-testid="auth-email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="capture@company.com"
                  className="w-full rounded-btn border border-border-default bg-surface px-3.5 py-2.5 text-sm text-ink-primary focus:outline-none focus:border-ink-primary"
                />
              </div>

              <div>
                <label className="bb-label-uppercase block text-ink-secondary mb-1.5">
                  Password
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  data-testid="auth-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 8 characters"
                  className="w-full rounded-btn border border-border-default bg-surface px-3.5 py-2.5 text-sm text-ink-primary focus:outline-none focus:border-ink-primary"
                />
              </div>

              <Button
                type="submit"
                variant="primary"
                disabled={submitting}
                data-testid="auth-submit"
                className="w-full py-3"
              >
                {submitting
                  ? "Authenticating..."
                  : mode === "login"
                  ? "Sign In to Workspace"
                  : "Create Workspace & Continue"}
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </form>
          </SurfaceCard>
        </div>
      </main>
    </div>
  );
}
