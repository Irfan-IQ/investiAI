import { useId, useState } from "react";
import type { Claim, Evidence, QuarantinedItem } from "../types/contracts";
import { ValidationBadge, VerificationBadge, formatTimestamp } from "./common";

/**
 * All source text is rendered as escaped React text. Never use innerHTML here: these
 * passages are untrusted content from the open internet.
 */

function SourceLink({ url }: { url: string | null }) {
  if (!url) return <span className="muted">no source URL</span>;
  return (
    <a href={url} target="_blank" rel="noopener noreferrer nofollow">
      open source
    </a>
  );
}

export function EvidenceDetail({ evidence }: { evidence: Evidence }) {
  const { locator, provenance } = evidence;
  const locatorParts = [
    locator.section ? `section: ${locator.section}` : null,
    locator.date ? `date: ${locator.date}` : null,
    locator.page !== null ? `page: ${locator.page}` : null,
    locator.row ? `rows: ${locator.row}` : null,
  ].filter(Boolean);

  return (
    <div className="evidence">
      <div className="evidence__head">
        <strong>{evidence.document_title}</strong>
        <VerificationBadge status={evidence.verification_status} />
      </div>
      <dl className="evidence__meta">
        <div>
          <dt>Publisher</dt>
          <dd>{provenance.publisher ?? provenance.provider}</dd>
        </div>
        <div>
          <dt>Published</dt>
          <dd>{formatTimestamp(evidence.published_at)}</dd>
        </div>
        <div>
          <dt>Retrieved</dt>
          <dd>{formatTimestamp(evidence.retrieved_at)}</dd>
        </div>
        <div>
          <dt>Type</dt>
          <dd>{evidence.source_type.replace(/_/g, " ")}</dd>
        </div>
        <div>
          <dt>Retrieved by</dt>
          <dd>
            {provenance.provider}
            {provenance.mode === "fixture" ? (
              <> · <strong>fixture, not a live fetch</strong></>
            ) : null}
          </dd>
        </div>
      </dl>
      <blockquote className="evidence__passage">{evidence.passage}</blockquote>
      <div className="evidence__foot">
        <SourceLink url={evidence.source_url} />
        {locatorParts.length ? <span className="muted">{locatorParts.join(" · ")}</span> : null}
        <span className="muted">hash {evidence.content_hash.slice(0, 12)}</span>
      </div>
      {evidence.verification_reasons.length ? (
        <ul className="reasons">
          {evidence.verification_reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      ) : null}
      {provenance.retrieval_note ? (
        <p className="muted small">{provenance.retrieval_note}</p>
      ) : null}
    </div>
  );
}

function CitationChip({
  evidenceId,
  evidenceById,
}: {
  evidenceId: string;
  evidenceById: Map<string, Evidence>;
}) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const evidence = evidenceById.get(evidenceId);

  if (!evidence) {
    return <span className="chip chip--missing">missing evidence {evidenceId}</span>;
  }
  return (
    <>
      <button
        type="button"
        className="chip"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="sr-only">
          {open ? "Hide source" : "Show source"} for citation{" "}
        </span>
        {open ? "hide" : "cite"} {evidenceId}
      </button>
      {open ? (
        <div id={panelId}>
          <EvidenceDetail evidence={evidence} />
        </div>
      ) : null}
    </>
  );
}

export function ClaimList({
  claims,
  evidenceById,
}: {
  claims: Claim[];
  evidenceById: Map<string, Evidence>;
}) {
  if (!claims.length) {
    return <p className="muted">No claims were made.</p>;
  }
  return (
    <ul className="claims">
      {claims.map((claim) => (
        <li key={claim.id} className="claim">
          <p className="claim__text">
            <span className={`kind kind--${claim.kind}`}>{claim.kind}</span> {claim.text}
          </p>
          <div className="claim__meta">
            <ValidationBadge status={claim.validation_status} />
            {claim.validation_reason ? (
              <span className="muted small">{claim.validation_reason}</span>
            ) : null}
          </div>
          <div className="claim__cites">
            {claim.evidence_ids.length ? (
              claim.evidence_ids.map((id) => (
                <CitationChip key={id} evidenceId={id} evidenceById={evidenceById} />
              ))
            ) : (
              <span className="muted small">no citation</span>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

export function QuarantineList({ items }: { items: QuarantinedItem[] }) {
  if (!items.length) {
    return <p className="muted">Nothing was quarantined in this run.</p>;
  }
  return (
    <ul className="quarantine">
      {items.map((item) => (
        <li key={item.id} className="quarantine__item">
          <div className="evidence__head">
            <strong>{item.document_title}</strong>
            <VerificationBadge status={item.verification_status} />
          </div>
          <blockquote className="evidence__passage">{item.passage}</blockquote>
          <ul className="reasons">
            {item.reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
            {item.injection_flags.map((flag) => (
              <li key={flag} className="reasons__flag">
                injection pattern: {flag}
              </li>
            ))}
          </ul>
          <div className="evidence__foot">
            <SourceLink url={item.source_url} />
            <span className="muted">excluded {formatTimestamp(item.quarantined_at)}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}
