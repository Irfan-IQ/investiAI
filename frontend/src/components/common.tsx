import { useId } from "react";
import type { ReactNode } from "react";
import { motion, useReducedMotion } from "motion/react";
import type { Mode, ValidationStatus, VerificationStatus } from "../types/contracts";
import { SignalLine, Skeleton } from "./ui";

export function Spinner({ label }: { label: string }) {
  const reduce = useReducedMotion();
  return (
    <div className="state" role="status">
      <motion.span className="spinner" aria-hidden="true" animate={reduce ? undefined : { rotate: 360 }} transition={{ duration: 0.8, ease: "linear", repeat: Infinity }} />
      <span>{label}</span><div className="state-skeleton" aria-hidden="true"><Skeleton /><Skeleton /></div>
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
      <SignalLine className="state--empty__signal" />
      <strong>{title}</strong>
      {hint ? <span>{hint}</span> : null}
    </div>
  );
}

/**
 * Fixture output must never be mistaken for a live model result, so the badge spells it
 * out rather than relying on colour alone.
 */
export function ModeBadge({ mode }: { mode: Mode }) {
  return (
    <span className={`badge badge--${mode}`}>
      {mode === "fixture" ? "Fixture · not model output" : "Live model"}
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
  return (
    <span className={`badge badge--${status}`}>
      <span className="sr-only">Verification status: </span>
      {VERIFICATION_LABELS[status]}
    </span>
  );
}

const VALIDATION_LABELS: Record<ValidationStatus, string> = {
  supported: "Cited and supported",
  unsupported: "Rejected: unsupported",
  unknown_evidence: "Rejected: unknown evidence",
  numeric_mismatch: "Rejected: number not in source",
};

export function ValidationBadge({ status }: { status: ValidationStatus }) {
  const tone = status === "supported" ? "verified" : "unverified";
  return (
    <span className={`badge badge--${tone}`}>
      <span className="sr-only">Claim check: </span>
      {VALIDATION_LABELS[status]}
    </span>
  );
}

/**
 * A labelled landmark. The heading names the region so screen-reader users can jump
 * between sections instead of meeting a row of unnamed "region" landmarks.
 */
export function Card({
  title,
  subtitle,
  action,
  children,
}: {
  title: string;
  subtitle?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
}) {
  const headingId = useId();
  const reduce = useReducedMotion();
  return (
    <motion.section className="card" aria-labelledby={headingId}
      initial={reduce ? false : { opacity: 0, y: 18 }}
      whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, amount: 0.08 }}
      transition={{ duration: 0.36 }}>
      <div className="card__header">
        <h2 id={headingId}>{title}</h2>
        {action}
      </div>
      {subtitle ? <p className="card__subtitle muted small">{subtitle}</p> : null}
      {children}
    </motion.section>
  );
}

/** Wide tables scroll horizontally on small screens instead of bursting the layout. */
export function TableWrap({ children, label }: { children: ReactNode; label: string }) {
  return (
    <div className="table-wrap" role="region" aria-label={label} tabIndex={0}>
      {children}
    </div>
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
