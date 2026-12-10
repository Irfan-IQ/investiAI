import { useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { FileQuestion, ScanSearch, ShieldX } from "lucide-react";
import type { ResearchRun, VerificationStatus } from "../types/contracts";
import { EmptyState } from "../components/common";
import { RejectedSourceCard } from "../components/evidence";
import { GlassCard, Pill, StatCount } from "../components/ui";

type Filter = "all" | Exclude<VerificationStatus, "verified">;
const FILTERS: { key: Filter; label: string }[] = [{ key: "all", label: "All" }, { key: "unverified", label: "Unverified" }, { key: "contradicted", label: "Contradicted" }, { key: "malicious", label: "Malicious" }];
export function RejectedSources({ run }: { run: ResearchRun | null }) {
  const [filter, setFilter] = useState<Filter>("all");
  const reduce = useReducedMotion();
  if (!run) return <EmptyState title="No sources to review yet." hint="Run research first to see which records passed verification and which were quarantined." />;
  const verified = run.evidence.filter(item => item.verification_status === "verified").length;
  const quarantined = run.quarantined_items.length;
  const total = verified + quarantined;
  const shown = run.quarantined_items.filter(item => filter === "all" || item.verification_status === filter);
  return <div className="stack rejected-page"><GlassCard className="rejected-intro"><ShieldX size={26} /><div><p className="eyebrow">REJECTED SOURCES</p><h2>Keep questionable inputs in view, and out of the forecast.</h2><p>Quarantine is an evidence decision. An unverified claim is not automatically false.</p></div></GlassCard>
    <div className="rejected-summary"><GlassCard><p className="eyebrow">VERIFICATION OUTCOME</p><div className="rejected-ratio" role="img" aria-label={`${verified} verified records and ${quarantined} quarantined inputs`} style={{ background: `conic-gradient(#21a87b 0 ${total ? verified / total * 100 : 0}%, #d7688e ${total ? verified / total * 100 : 0}% 100%)` }}><div><strong>{total || "0"}</strong><small>reviewed</small></div></div><div className="rejected-ratio__legend"><span><i /> <StatCount value={verified} /> verified</span><span><i /> <StatCount value={quarantined} /> quarantined</span></div></GlassCard><GlassCard><p className="eyebrow">WHY THIS WAS KEPT OUT</p><h2>Verification before debate</h2><div className="rejected-defences"><p><ScanSearch size={17} /> Source provenance, passage support and corroboration are checked before analyst context is built.</p><p><FileQuestion size={17} /> Duplicated hype, unsubstantiated allegations and model-directed instructions are flagged.</p><p><ShieldX size={17} /> Quarantined content does not change the trusted forecast or paper allocation.</p></div><p className="muted small">Automated checks are imperfect. Open each record to inspect its specific reasons and source.</p></GlassCard></div>
    <GlassCard><div className="rejected-list-head"><div><p className="eyebrow">QUARANTINE LOG</p><h2>{shown.length} {filter === "all" ? "items" : filter + " items"}</h2></div><Pill tone="warn">Run {run.id}</Pill></div><div className="rejected-filters" role="group" aria-label="Filter rejected sources">{FILTERS.map(item => <button key={item.key} type="button" aria-pressed={filter === item.key} className={filter === item.key ? "active" : ""} onClick={() => setFilter(item.key)}>{item.label}<span>{item.key === "all" ? quarantined : run.quarantined_items.filter(source => source.verification_status === item.key).length}</span></button>)}</div>{shown.length ? <ul className="rejected-masonry">{shown.map((item, index) => <motion.div key={item.id} initial={reduce ? false : { opacity: 0, y: 12 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: .3, delay: reduce ? 0 : Math.min(index * .07, .35) }}><RejectedSourceCard item={item} /></motion.div>)}</ul> : <p className="muted">No {filter === "all" ? "quarantined" : filter} items in this run.</p>}</GlassCard>
  </div>;
}
