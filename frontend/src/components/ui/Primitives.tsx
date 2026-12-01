"use client";

import React from "react";
import { clsx } from "clsx";
import { AlertTriangle, CheckCircle2, ShieldAlert } from "lucide-react";

export function BidBaseLogo() {
  return (
    <div className="flex items-center gap-2.5">
      <div className="h-7 w-7 rounded-btn bg-action-primary flex items-center justify-center text-white">
        <svg
          width="16"
          height="16"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <rect x="2" y="2" width="5" height="5" fill="currentColor" />
          <rect x="9" y="2" width="5" height="5" fill="currentColor" opacity="0.55" />
          <rect x="2" y="9" width="5" height="5" fill="currentColor" opacity="0.55" />
          <rect x="9" y="9" width="5" height="5" fill="currentColor" />
        </svg>
      </div>
      <div className="leading-tight">
        <div className="text-[14px] font-bold tracking-tight text-ink-primary">
          Bid Base
        </div>
        <div className="text-[9px] font-bold uppercase tracking-[0.14em] text-ink-muted">
          Procurement Intelligence
        </div>
      </div>
    </div>
  );
}

type ButtonVariant = "primary" | "green" | "outline" | "danger" | "ghost";

export function Button({
  variant = "primary",
  className,
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
}) {
  const styles: Record<ButtonVariant, string> = {
    primary:
      "bg-action-primary text-white hover:bg-[#292524] border border-action-primary",
    green:
      "bg-action-green text-white hover:bg-[#166534] border border-action-green",
    outline:
      "bg-surface text-ink-primary border border-[#CBD5E1] hover:border-ink-primary",
    danger:
      "bg-[#B91C1C] text-white hover:bg-[#991B1B] border border-[#B91C1C]",
    ghost:
      "bg-transparent text-ink-secondary hover:bg-surface-subtle border border-transparent",
  };

  return (
    <button
      {...props}
      className={clsx(
        "inline-flex items-center justify-center gap-1.5 rounded-btn px-4 py-2 text-[11px] font-bold uppercase tracking-[0.08em] transition-colors disabled:opacity-50 disabled:cursor-not-allowed",
        styles[variant],
        className
      )}
    >
      {children}
    </button>
  );
}

export type BadgeTone =
  | "neutral"
  | "blue"
  | "green"
  | "orange"
  | "purple"
  | "pink"
  | "red";

const BADGE_TONES: Record<BadgeTone, string> = {
  neutral: "bg-[#F4F4F5] text-[#475569] border-[#E2E8F0]",
  blue: "bg-[#EFF6FF] text-[#1D4ED8] border-[#BFDBFE]",
  green: "bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]",
  orange: "bg-[#FFF7ED] text-[#C2410C] border-[#FED7AA]",
  purple: "bg-[#FAF5FF] text-[#7E22CE] border-[#E9D5FF]",
  pink: "bg-[#FFF1F2] text-[#BE123C] border-[#FECDD3]",
  red: "bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]",
};

export function Badge({
  tone = "neutral",
  className,
  children,
}: {
  tone?: BadgeTone;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 rounded-badge border px-2 py-0.5 text-[10px] font-bold uppercase tracking-[0.06em]",
        BADGE_TONES[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

const ACCENT_BORDER: Record<string, string> = {
  blue: "border-t-2 border-t-[#93C5FD]",
  green: "border-t-2 border-t-[#86EFAC]",
  orange: "border-t-2 border-t-[#FDBA74]",
  purple: "border-t-2 border-t-[#D8B4FE]",
  pink: "border-t-2 border-t-[#FDA4AF]",
};

export function SurfaceCard({
  dotted = false,
  accent,
  className,
  children,
}: {
  dotted?: boolean;
  accent?: "blue" | "green" | "orange" | "purple" | "pink";
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      className={clsx(
        "rounded-card border border-border-default bg-surface p-5 shadow-card",
        dotted && "bg-dot-grid",
        accent && ACCENT_BORDER[accent],
        className
      )}
    >
      {children}
    </div>
  );
}

export function KpiTile({
  label,
  value,
  sub,
  tone = "neutral",
}: {
  label: string;
  value: string | number;
  sub?: string;
  tone?: BadgeTone;
}) {
  return (
    <SurfaceCard className="p-4">
      <div className="bb-label-uppercase text-ink-muted">{label}</div>
      <div className="mt-1.5 flex items-baseline justify-between gap-2">
        <div className="text-xl font-bold text-ink-primary tabular-nums-currency">
          {value}
        </div>
        {sub ? <Badge tone={tone}>{sub}</Badge> : null}
      </div>
    </SurfaceCard>
  );
}

export function SectionHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow: string;
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 border-b border-border-default pb-4">
      <div>
        <div className="bb-label-uppercase text-ink-muted">{eyebrow}</div>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-ink-primary">
          {title}
        </h1>
        {description ? (
          <p className="mt-1 text-sm text-ink-secondary">{description}</p>
        ) : null}
      </div>
      {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function ConvergenceBanner({
  branch,
  confidence,
  retriesUsed,
  recommendedAction,
}: {
  branch: string;
  confidence: string;
  retriesUsed: number;
  recommendedAction: string;
}) {
  if (branch === "proceed") {
    return (
      <div className="flex items-center justify-between gap-4 rounded-card border border-[#BBF7D0] bg-[#F0FDF4] p-4">
        <div className="flex items-center gap-3">
          <CheckCircle2 className="h-5 w-5 text-[#15803D]" />
          <div>
            <div className="text-xs font-bold uppercase tracking-[0.08em] text-[#15803D]">
              Convergence Guard: Proceed (&gt; 0.70)
            </div>
            <div className="text-xs text-[#166534]">
              Confidence {confidence} | Retries {retriesUsed} | Recommended:{" "}
              <strong className="uppercase">{recommendedAction}</strong>
            </div>
          </div>
        </div>
        <Badge tone="green">VERIFIED</Badge>
      </div>
    );
  }
  if (branch === "critique_reretrieve") {
    return (
      <div className="flex items-center justify-between gap-4 rounded-card border border-[#FED7AA] bg-[#FFF7ED] p-4">
        <div className="flex items-center gap-3">
          <AlertTriangle className="h-5 w-5 text-[#C2410C]" />
          <div>
            <div className="text-xs font-bold uppercase tracking-[0.08em] text-[#C2410C]">
              Convergence Guard: Critique &amp; Re-Retrieve (0.50–0.70)
            </div>
            <div className="text-xs text-[#9A3412]">
              Confidence {confidence} | Retries {retriesUsed} | Recommended:{" "}
              <strong className="uppercase">{recommendedAction}</strong>
            </div>
          </div>
        </div>
        <Badge tone="orange">CRITIQUE LOOP</Badge>
      </div>
    );
  }
  return (
    <div className="flex items-center justify-between gap-4 rounded-card border border-[#E9D5FF] bg-[#FAF5FF] p-4">
      <div className="flex items-center gap-3">
        <ShieldAlert className="h-5 w-5 text-[#7E22CE]" />
        <div>
          <div className="text-xs font-bold uppercase tracking-[0.08em] text-[#7E22CE]">
            Convergence Guard: Human Decision Required (&lt; 0.50 or Conflict)
          </div>
          <div className="text-xs text-[#6B21A8]">
            Confidence {confidence} | Retries {retriesUsed} | Recommended:{" "}
            <strong className="uppercase">{recommendedAction}</strong>
          </div>
        </div>
      </div>
      <Badge tone="purple">ESCALATED</Badge>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <SurfaceCard dotted className="py-10 text-center">
      <h3 className="text-sm font-bold uppercase tracking-tight text-ink-primary">
        {title}
      </h3>
      <p className="mx-auto mt-1 max-w-md text-xs text-ink-secondary">
        {description}
      </p>
      {action ? <div className="mt-4">{action}</div> : null}
    </SurfaceCard>
  );
}

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="rounded-card border border-border-default bg-surface p-6 text-xs font-medium text-ink-muted">
      {label}
    </div>
  );
}
