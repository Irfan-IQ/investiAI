import { useMemo, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { ArrowRightLeft, ChartNoAxesCombined, CheckCircle2, Gavel, Scale, TrendingDown, TrendingUp, XCircle } from "lucide-react";
import type { AgentReport, AgentRole, Evidence, ResearchRun } from "../types/contracts";
import { Card, EmptyState, ModeBadge } from "../components/common";
import { ClaimList, EvidenceDetail, QuarantineList } from "../components/evidence";
import { GlassCard, Pill, Stamp, StatCount } from "../components/ui";
import { EvidenceGraph } from "./EvidenceGraph";

const ROLE_TITLES: Record<AgentRole, string> = { bull: "Bull analyst", bear: "Bear analyst", quant: "Quant analyst", judge: "Judge" };
const ROLE_ICONS = { bull: TrendingUp, bear: TrendingDown, quant: ChartNoAxesCombined, judge: Scale };

function AnalystCard({ report, evidenceById, runId, index }: { report: AgentReport; evidenceById: Map<string, Evidence>; runId: string; index: number }) {
  const reduce = useReducedMotion();
  const Icon = ROLE_ICONS[report.role];
  return <motion.div className={`debate-agent debate-agent--${report.role}`} initial={reduce ? false : { opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: reduce ? 0 : .12 * index }}>
    <div className="debate-agent__head"><span className="debate-agent__avatar"><Icon size={22} /></span><div><p className="eyebrow">INDEPENDENT ANALYST</p><h2>{ROLE_TITLES[report.role]}</h2></div><ModeBadge mode={report.mode} /></div>
    <Pill tone={report.role === "bull" ? "verified" : report.role === "bear" ? "bad" : "accent"}>{report.proposed_outlook}</Pill>
    <h3>Arguments</h3>{report.arguments.length ? <ul className="reasons">{report.arguments.map(argument => <li key={argument}>{argument}</li>)}</ul> : <p className="muted">No supported arguments recorded.</p>}
    <h3>Counterarguments</h3>{report.counterarguments.length ? <ul className="reasons">{report.counterarguments.map(item => <li key={item}>{item}</li>)}</ul> : <p className="muted">No counterarguments recorded.</p>}
    <h3>Claims and citations</h3><ClaimList claims={report.claims} evidenceById={evidenceById} runId={runId} />
    <h3>Uncertainty</h3><p className="muted">{report.uncertainty}</p>
    {report.model_name ? <p className="muted small">Model: {report.model_name}</p> : <p className="muted small">Fixture report, not model output.</p>}
  </motion.div>;
}

export function AgentDebate({ run }: { run: ResearchRun | null }) {
  const reduce = useReducedMotion();
  const [view, setView] = useState<"debate" | "graph">("debate");
  const evidenceById = useMemo(
    () => new Map((run?.evidence ?? []).map(evidence => [evidence.id, evidence])),
    [run?.evidence],
  );
  const { claims, supported, rejected, bull, bear, quant } = useMemo(() => {
    const reports = run?.agent_reports ?? [];
    const allClaims = [...reports.flatMap(r => r.claims), ...(run?.thesis?.supporting_claims ?? [])];
    const supportedCount = allClaims.filter(c => c.validation_status === "supported").length;
    const byRole = new Map(reports.map(r => [r.role, r]));
    return {
      claims: allClaims,
      supported: supportedCount,
      rejected: allClaims.length - supportedCount,
      bull: byRole.get("bull"),
      bear: byRole.get("bear"),
      quant: byRole.get("quant"),
    };
  }, [run?.agent_reports, run?.thesis]);
  if (!run) return <EmptyState title="No research run loaded." hint="Run research from the dashboard first, then return to read the debate." />;
  return <div className="stack debate-arena">
    <div className="debate-view-tabs" role="tablist" aria-label="Debate sections"><button type="button" role="tab" aria-selected={view === "debate"} className={view === "debate" ? "active" : ""} onClick={() => setView("debate")}>Debate arena</button><button type="button" role="tab" aria-selected={view === "graph"} className={view === "graph" ? "active" : ""} onClick={() => setView("graph")}>Evidence graph</button></div>
    {view === "graph" ? <EvidenceGraph run={run} /> : <>
    <GlassCard className="debate-intro"><p className="eyebrow">THE DEBATE ARENA</p><h2>Three independent views. One evidence-backed verdict.</h2><p>Every analyst sees verified records only. Quarantined inputs remain outside the debate.</p><div className="debate-counts"><span><StatCount value={claims.length} /> claims</span><span><CheckCircle2 size={15} /><StatCount value={supported} /> supported</span><span><XCircle size={15} /><StatCount value={rejected} /> rejected</span><span>{run.evidence.length} verified records · {run.quarantined_items.length} quarantined</span></div></GlassCard>
    <div className="debate-versus">{bull ? <AnalystCard report={bull} evidenceById={evidenceById} runId={run.id} index={0} /> : <Card title="Bull analyst">No Bull report was returned.</Card>}<motion.span className="debate-vs" initial={reduce ? false : { opacity: 0, scale: 2.4, rotate: -14 }} animate={{ opacity: 1, scale: 1, rotate: 0 }} transition={{ type: "spring", stiffness: 380, damping: 18 }}>VS</motion.span>{bear ? <AnalystCard report={bear} evidenceById={evidenceById} runId={run.id} index={1} /> : <Card title="Bear analyst">No Bear report was returned.</Card>}</div>
    {quant ? <div className="debate-quant"><AnalystCard report={quant} evidenceById={evidenceById} runId={run.id} index={2} /></div> : <Card title="Quant analyst">No Quant report was returned.</Card>}
    <Card title="Cross-examination" action={<ArrowRightLeft size={19} aria-hidden="true" />}>
      {run.rebuttals.length ? <div className="debate-rebuttals">{run.rebuttals.map((rebuttal, index) => <motion.div key={rebuttal.id} className={`debate-rebuttal debate-rebuttal--${rebuttal.role}`} initial={reduce ? false : { opacity: 0, x: index % 2 ? 14 : -14 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }} transition={{ delay: reduce ? 0 : index * .1 }}><div className="debate-rebuttal__arrow"><span className={`debate-rebuttal__from debate-rebuttal__from--${rebuttal.role}`}>{ROLE_TITLES[rebuttal.role]}</span><span className="debate-rebuttal__to-icon" aria-hidden="true"><ArrowRightLeft size={13} /></span><span className={`debate-rebuttal__to debate-rebuttal__to--${rebuttal.responds_to}`}>{ROLE_TITLES[rebuttal.responds_to]}</span></div><ul className="reasons">{rebuttal.points.map(point => <li key={point}>{point}</li>)}</ul>{rebuttal.concessions.length ? <div className="debate-concessions"><Pill tone="warn">Concession</Pill><ul className="reasons">{rebuttal.concessions.map(item => <li key={item}>{item}</li>)}</ul></div> : null}<ModeBadge mode={rebuttal.mode} /></motion.div>)}</div> : <p className="muted">No rebuttal round was recorded.</p>}
    </Card>
    <motion.div className="debate-judge" initial={reduce ? false : { opacity: 0, y: 22 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }}><div className="debate-judge__head"><span><Gavel size={23} /></span><div><p className="eyebrow">THE SEPARATE JUDGE</p><h2>Verdict</h2></div>{run.thesis ? <Stamp tone="verified">{run.thesis.mode === "fixture" ? "FIXTURE (NOT MODEL OUTPUT)" : "LIVE MODEL"}</Stamp> : null}</div>
      {run.thesis ? <><p className="debate-judge__summary">{run.thesis.summary}</p><h3>In plain language</h3><p>{run.thesis.beginner_explanation}</p><h3>Outlook</h3><p>{run.thesis.outlook}</p><h3>Key disagreements</h3>{run.thesis.key_disagreements.length ? <ul className="reasons">{run.thesis.key_disagreements.map(item => <li key={item}>{item}</li>)}</ul> : <p className="muted">No disagreements recorded.</p>}<h3>Uncertainty</h3><p className="muted">{run.thesis.uncertainty}</p><h3>Supporting claims</h3><ClaimList claims={run.thesis.supporting_claims} evidenceById={evidenceById} runId={run.id} /><p className="muted small">{run.thesis.mode === "fixture" ? "Deterministic fixture, not a hosted model response." : `Model: ${run.thesis.model_name ?? "unavailable"}`}</p></> : <p>No Judge thesis was returned.</p>}
    </motion.div>
    <Card title={`Rejected and quarantined inputs (${run.quarantined_items.length})`}><p className="muted small">These inputs were excluded from every analyst's context and did not inform the trusted forecast.</p><QuarantineList items={run.quarantined_items} /></Card>
    <Card title={`Full evidence set (${run.evidence.length})`}>{run.evidence.length ? run.evidence.map(evidence => <EvidenceDetail key={evidence.id} evidence={evidence} />) : <p className="muted">No evidence passed verification in this run.</p>}</Card></>}
  </div>;
}
