import { useMemo, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { GitBranch, Link2, ShieldCheck } from "lucide-react";
import type { ClaimDependency, Evidence, ResearchRun } from "../types/contracts";
import { EvidenceDetail } from "../components/evidence";
import { Drawer, GlassCard, Pill } from "../components/ui";

export function EvidenceGraph({ run }: { run: ResearchRun }) {
  const reduce = useReducedMotion();
  const [hover, setHover] = useState<string | null>(null);
  const [selected, setSelected] = useState<Evidence | null>(null);
  const graph = run.dependency_graph;
  const { claims, sourceIds, evidenceById, edges } = useMemo(() => {
    const claimsById = new Map<string, ClaimDependency>();
    for (const claim of graph?.claims ?? []) {
      const prior = claimsById.get(claim.claim_id);
      if (prior) claimsById.set(claim.claim_id, { ...prior, sources: [...prior.sources, ...claim.sources], downstream_ids: [...new Set([...prior.downstream_ids, ...claim.downstream_ids])] });
      else claimsById.set(claim.claim_id, claim);
    }
    const claimList = [...claimsById.values()];
    const srcIds = [...new Set(claimList.flatMap(c => c.sources.map(s => s.evidence_id)))];
    const evById = new Map(run.evidence.map(item => [item.id, item]));
    const seen = new Set<string>();
    const edgeList = claimList.flatMap((c, claimIndex) => c.sources.map(s => ({ claim: c, claimIndex, sourceId: s.evidence_id, sourceIndex: srcIds.indexOf(s.evidence_id) })))
      .filter(edge => { const key = `${edge.claim.claim_id}|${edge.sourceId}`; if (seen.has(key)) return false; seen.add(key); return true; });
    return { claims: claimList, sourceIds: srcIds, evidenceById: evById, edges: edgeList };
  }, [graph, run.evidence]);
  if (!graph?.claims.length) return <GlassCard><h2>Evidence graph unavailable</h2><p className="muted">This run did not return claim-to-passage dependencies.</p></GlassCard>;
  const height = Math.max(claims.length, sourceIds.length) * 112;
  const linked = (claimId: string, sourceId: string) => hover === null || hover === claimId || hover === sourceId || (hover.startsWith("claim:") && hover === `claim:${claimId}`) || (hover.startsWith("source:") && hover === `source:${sourceId}`);
  return <div className="stack graph-screen"><GlassCard className="graph-intro"><GitBranch size={23} /><div><p className="eyebrow">EVIDENCE DEPENDENCY GRAPH</p><h2>Trace a claim back to a passage.</h2><p>Hover a claim or source to follow its links. Select a source to inspect the verified record.</p></div></GlassCard>
    <GlassCard><div className="graph-key"><span><i /> Supported link</span><span><ShieldCheck size={15} /> Verified record</span></div><div className="graph-layout"><div className="graph-column" aria-label="Claims">{claims.map(claim => <motion.div key={claim.claim_id} className={`graph-node graph-node--claim ${hover && !edges.some(edge => edge.claim.claim_id === claim.claim_id && linked(claim.claim_id, edge.sourceId)) ? "graph-node--dim" : ""}`} onMouseEnter={() => setHover(`claim:${claim.claim_id}`)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(`claim:${claim.claim_id}`)} onBlur={() => setHover(null)} tabIndex={0} initial={reduce ? false : { opacity: 0, x: -12 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }}><small>{claim.originating_agent} · {claim.claim_id}</small><strong>{claim.claim_text}</strong>{claim.downstream_ids.length ? <span>Used by: {claim.downstream_ids.join(", ")}</span> : null}</motion.div>)}</div>
      <svg className="graph-curves" viewBox={`0 0 120 ${height}`} preserveAspectRatio="none" role="img" aria-label={`${edges.length} claim to source links`}>{edges.map((edge, index) => <motion.path key={`${edge.claim.claim_id}-${edge.sourceId}-${index}`} d={`M 0 ${edge.claimIndex * 112 + 48} C 55 ${edge.claimIndex * 112 + 48}, 65 ${edge.sourceIndex * 112 + 48}, 120 ${edge.sourceIndex * 112 + 48}`} fill="none" stroke={hover && !linked(edge.claim.claim_id, edge.sourceId) ? "#ddd7e8" : "#7754da"} strokeWidth={hover && linked(edge.claim.claim_id, edge.sourceId) ? 3 : 2} initial={reduce ? false : { pathLength: 0, opacity: 0 }} whileInView={{ pathLength: 1, opacity: 0.9 }} viewport={{ once: true }} transition={{ duration: reduce ? 0 : .55, delay: reduce ? 0 : Math.min(index * .08, .4) }} />)}</svg>
      <div className="graph-column" aria-label="Source passages">{sourceIds.map(id => { const item = evidenceById.get(id); const used = edges.some(edge => edge.sourceId === id); return <button type="button" key={id} className={`graph-node graph-node--source ${hover && !edges.some(edge => edge.sourceId === id && linked(edge.claim.claim_id, id)) ? "graph-node--dim" : ""}`} onMouseEnter={() => setHover(`source:${id}`)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(`source:${id}`)} onBlur={() => setHover(null)} onClick={() => { if (item) setSelected(item); }} disabled={!item || !used}><small>{id} · {item?.source_type.replace(/_/g, " ") ?? "unavailable"}</small><strong>{item?.document_title ?? "Record not in verified evidence"}</strong><span>{item?.passage ?? "No passage available."}</span>{item ? <Pill tone="verified">Open source</Pill> : <Pill tone="bad">Missing record</Pill>}</button>; })}</div></div><p className="graph-note"><Link2 size={15} />{graph.note || "A dependency link records citation support; it does not prove that one event caused a market move."}</p><p className="muted small">A citation shows where a claim came from. Correlation alone does not establish causation.</p></GlassCard>
    <Drawer open={selected !== null} onClose={() => setSelected(null)} title={selected ? `Evidence ${selected.id}` : "Evidence"}>{selected ? <EvidenceDetail evidence={selected} /> : null}</Drawer>
  </div>;
}
