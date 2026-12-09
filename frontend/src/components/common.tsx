import type { ReactNode } from "react";
import type { Mode, ValidationStatus, VerificationStatus } from "../types/contracts";

export function Spinner({ label }: { label: string }) {
  return (
    <div className="state" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="state state--error" role="alert">
      <strong>Something went wrong.</strong>
      <span>{message}</span>
      {onRetry ? (
        <button type="button" className="btn btn--small" onClick={onRetry}>
          Try again
        </button>
      ) : null}
    </div>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="state state--empty">
      <strong>{title}</strong>
      {hint ? <span>{hint}</span> : null}
    </div>
  );
}

export function ModeBadge({ mode }: { mode: Mode }) {
  return (
    <span className={`badge badge--${mode}`}>
      {mode === "fixture" ? "Fixture (not model output)" : "Live model"}
    </span>
  );
}

const VERIFICATION_LABELS: Record<VerificationStatus, string> = {
  verified: "Verified",
  unverified: "Unverified",
  contradicted: "Contradicted",
  malicious: "Malicious",
};

export function VerificationBadge({ status }: { status: VerificationStatus }) {
  return <span className={`badge badge--${status}`}>{VERIFICATION_LABELS[status]}</span>;
}

const VALIDATION_LABELS: Record<ValidationStatus, string> = {
  supported: "Cited and supported",
  unsupported: "Rejected: unsupported",
  unknown_evidence: "Rejected: unknown evidence",
  numeric_mismatch: "Rejected: number not in source",
};

export function ValidationBadge({ status }: { status: ValidationStatus }) {
  const tone = status === "supported" ? "verified" : "unverified";
  return <span className={`badge badge--${tone}`}>{VALIDATION_LABELS[status]}</span>;
}

export function Card({
  title,
  action,
  children,
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="card">
      <header className="card__header">
        <h2>{title}</h2>
        {action}
      </header>
      {children}
    </section>
  );
}

export function Disclosure() {
  return (
    <div className="disclosure" role="note">
      <strong>Educational research and paper trading only.</strong> This is not investment
      advice. Nothing here promises returns, no real trade is placed, and no brokerage is
      connected. Probabilities are historical frequencies with known limitations.
    </div>
  );
}

export function formatPercent(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "unavailable";
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatCurrency(value: number): string {
  return `₹${value.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

export function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "unknown";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "unknown";
  return `${parsed.toISOString().replace("T", " ").slice(0, 16)} UTC`;
}
