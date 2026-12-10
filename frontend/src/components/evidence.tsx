import { useId, useState } from "react";
import { CheckCircle2, Clipboard, ExternalLink, GitBranch, XCircle } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import type { Claim, Evidence, EvidenceImpact, QuarantinedItem } from "../types/contracts";
import { api } from "../services/api";
import { ValidationBadge, VerificationBadge, formatTimestamp } from "./common";
import { Drawer, Pill, Stamp } from "./ui";

// Untrusted passages remain React text throughout. External links require HTTP(S).
function safeUrl(raw: string | null): string | null {
  if (!raw) return null;
  try { const url = new URL(raw); return url.protocol === "https:" || url.protocol === "http:" ? url.href : null; } catch { return null; }
}
function SourceLink({ url }: { url: string | null }) {
  const safe = safeUrl(url);
  return safe ? <a href={safe} target="_blank" rel="noopener noreferrer nofollow">Open source <ExternalLink size={13} aria-hidden="true" /></a> : <span className="muted">Source URL unavailable</span>;
}
function locatorLabel(evidence: Evidence): string {
  const { locator } = evidence;
  return [locator.section && `section ${locator.section}`, locator.page !== null && `page ${locator.page}`, locator.row && `row ${locator.row}`, locator.date && `date ${locator.date}`].filter(Boolean).join(" · ") || "Locator unavailable";
}
function HighlightedPassage({ passage, phrase }: { passage: string; phrase?: string }) {
  if (!phrase) return <>{passage}</>;
  const words = phrase.split(/\s+/).filter(word => word.length >= 5);
  const match = words.find(word => passage.toLowerCase().includes(word.toLowerCase()));
  if (!match) return <>{passage}</>;
  const index = passage.toLowerCase().indexOf(match.toLowerCase());
  return <>{passage.slice(0, index)}<mark>{passage.slice(index, index + match.length)}</mark>{passage.slice(index + match.length)}</>;
}
export function EvidenceDetail({ evidence, phrase }: { evidence: Evidence; phrase?: string }) {
  return <article className="evidence">
    <div className="evidence__head"><strong>{evidence.document_title}</strong><VerificationBadge status={evidence.verification_status} /></div>
    <dl className="evidence__meta">
      <div><dt>Publisher</dt><dd>{evidence.provenance.publisher ?? "unavailable"}</dd></div>
      <div><dt>Domain</dt><dd>{evidence.provenance.publisher_domain ?? "unavailable"}</dd></div>
      <div><dt>Published</dt><dd>{formatTimestamp(evidence.published_at)}</dd></div>
      <div><dt>Retrieved</dt><dd>{formatTimestamp(evidence.retrieved_at)}</dd></div>
      <div><dt>Type</dt><dd>{evidence.source_type.replace(/_/g, " ")}</dd></div>
      <div><dt>Provider</dt><dd>{evidence.provenance.provider}{evidence.provenance.mode === "fixture" ? " · fixture, not a live fetch" : ""}</dd></div>
    </dl>
    <blockquote className="evidence__passage"><HighlightedPassage passage={evidence.passage} phrase={phrase} /></blockquote>
    <div className="evidence__foot"><SourceLink url={evidence.source_url} /><span>{locatorLabel(evidence)}</span></div>
    <div className="evidence__hash"><span>Content hash <code>{evidence.content_hash}</code></span><button type="button" className="icon-button" aria-label="Copy content hash" onClick={() => void navigator.clipboard?.writeText(evidence.content_hash)}><Clipboard size={15} /></button></div>
    {evidence.verification_reasons.length ? <ul className="reasons">{evidence.verification_reasons.map(reason => <li key={reason}>{reason}</li>)}</ul> : null}
    {evidence.provenance.retrieval_note ? <p className="muted small">{evidence.provenance.retrieval_note}</p> : null}
  </article>;
}
export function CitationChip({ evidenceId, evidenceById, runId, claimText }: { evidenceId: string; evidenceById: Map<string, Evidence>; runId?: string; claimText?: string }) {
  const [open, setOpen] = useState(false);
  const [impact, setImpact] = useState<EvidenceImpact | null>(null);
  const [impactError, setImpactError] = useState<string | null>(null);
  const hoverId = useId();
  const evidence = evidenceById.get(evidenceId);
  if (!evidence) return <span className="chip chip--missing">missing evidence {evidenceId}</span>;
  async function loadImpact() {
    if (!runId) { setImpactError("Run ID unavailable for impact lookup."); return; }
    try { setImpactError(null); setImpact(await api.getEvidenceImpact(runId, evidenceId)); }
    catch { setImpactError("Impact analysis unavailable. Please retry."); }
  }
  return <span className="citation-wrap">
    <button type="button" className="chip" aria-describedby={hoverId} onClick={() => setOpen(true)}>↗ {evidenceId}</button>
    <span id={hoverId} className="citation-hover" role="tooltip"><strong>{evidence.provenance.publisher ?? evidence.provenance.provider}</strong><small>{formatTimestamp(evidence.published_at)}</small><span>{evidence.passage}</span></span>
    <Drawer open={open} onClose={() => setOpen(false)} title={`Evidence ${evidenceId}`}><EvidenceDetail evidence={evidence} phrase={claimText} /><button type="button" className="btn btn--small" onClick={() => void loadImpact()}><GitBranch size={15} aria-hidden="true" /> Impact</button>{impactError ? <p role="alert">{impactError}</p> : null}{impact ? <div className="impact-panel"><h3>Downstream impact</h3><p>Dependent claims: {impact.claim_ids.length ? impact.claim_ids.join(", ") : "none"}</p><p>Thesis: {impact.thesis_may_depend ? "may depend" : "no recorded dependency"}</p><p>Forecast: {impact.forecast_depends ? "depends" : "no recorded dependency"}</p><p>Scenario: {impact.scenario_depends ? "depends" : "no recorded dependency"}</p><p>Linked portfolios: {impact.portfolio_ids.join(", ") || "none"}</p><p className="muted small">{impact.note}</p></div> : null}</Drawer>
  </span>;
}
export function ClaimList({ claims, evidenceById, runId }: { claims: Claim[]; evidenceById: Map<string, Evidence>; runId?: string }) {
  const reduce = useReducedMotion();
  if (!claims.length) return <p className="muted">No claims were made.</p>;
  return <ul className="claims">{claims.map((claim, index) => <motion.li key={claim.id} className={claim.validation_status === "supported" ? "claim" : "claim claim--rejected"} initial={reduce ? false : { opacity: 0, y: 9 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ delay: reduce ? 0 : index * .06 }}><p className="claim__text"><span className={`kind kind--${claim.kind}`}>{claim.kind}</span> {claim.text}</p><div className="claim__meta">{claim.validation_status === "supported" ? <CheckCircle2 size={15} color="#087e5f" aria-label="Supported" /> : <XCircle size={15} color="#b12c55" aria-label="Rejected" />}<ValidationBadge status={claim.validation_status} />{claim.validation_reason ? <span className="muted small">{claim.validation_reason}</span> : null}</div><div className="claim__cites">{claim.evidence_ids.length ? claim.evidence_ids.map(id => <CitationChip key={id} evidenceId={id} evidenceById={evidenceById} runId={runId} claimText={claim.text} />) : <span className="muted small">no citation</span>}</div></motion.li>)}</ul>;
}
function FlaggedPassage({ passage, flags }: { passage: string; flags: string[] }) {
  const match = flags.find(flag => flag && passage.toLowerCase().includes(flag.toLowerCase()));
  if (!match) return <>{passage}</>;
  const index = passage.toLowerCase().indexOf(match.toLowerCase());
  return <>{passage.slice(0, index)}<mark className="flag-mark">{passage.slice(index, index + match.length)}</mark>{passage.slice(index + match.length)}</>;
}
export function RejectedSourceCard({ item }: { item: QuarantinedItem }) {
  const domain = safeUrl(item.source_url) ? new URL(item.source_url!).hostname : null;
  return <li className="quarantine__item"><div className="evidence__head"><strong>{item.document_title}</strong><Stamp tone={item.verification_status === "malicious" ? "bad" : "warn"}>{item.verification_status.toUpperCase()}</Stamp></div><blockquote className="evidence__passage"><FlaggedPassage passage={item.passage} flags={item.injection_flags} /></blockquote><div className="reason-chips">{item.reasons.map(reason => <Pill key={reason} tone="bad">{reason}</Pill>)}{item.injection_flags.map(flag => <Pill key={flag} tone="bad">Flag: {flag}</Pill>)}</div><div className="evidence__foot"><span>Publisher: unavailable · Domain: {domain ?? "unavailable"}</span><SourceLink url={item.source_url} /><span>Quarantined {formatTimestamp(item.quarantined_at)}</span></div></li>;
}
export function QuarantineList({ items }: { items: QuarantinedItem[] }) {
  if (!items.length) return <p className="muted">Nothing was quarantined in this run.</p>;
  return <ul className="quarantine">{items.map(item => <RejectedSourceCard key={item.id} item={item} />)}</ul>;
}
