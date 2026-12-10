import { useEffect, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { Check, Circle, LoaderCircle } from "lucide-react";
import type { StageStatus } from "../types/contracts";
import { SignalLine } from "./ui";

const steps = [
  ["Fetch data", ["market_data", "news", "filings"]],
  ["Verify sources", ["verification"]],
  ["Debate", ["debate"]],
  ["Validate claims", ["claim_validation", "validation"]],
  ["Forecast", ["forecast"]],
] as const;

export function PipelineStepper({ stages, running }: { stages: StageStatus[]; running: boolean }) {
  const [elapsed, setElapsed] = useState(0);
  const reduce = useReducedMotion();
  useEffect(() => { if (!running) return; const start = Date.now(); const timer = window.setInterval(() => setElapsed(Date.now() - start), 300); return () => window.clearInterval(timer); }, [running]);
  const observed = stages.length > 0;
  const fallback = Math.min(4, Math.floor(elapsed / 1600));
  return <section className="stepper" aria-label="Research pipeline progress" role={running ? "status" : undefined}>
    <div className="stepper__head"><div><p className="eyebrow">RESEARCH PIPELINE</p><h2>{running ? "Finding the signal…" : "Research trail"}</h2></div><SignalLine className="stepper__signal" animated={running} /></div>
    <ol className="stepper__list">{steps.map(([label, names], index) => {
      const matching = stages.filter(stage => (names as readonly string[]).includes(stage.name));
      const complete = matching.some(stage => stage.status === "complete") || (!running && index < 4 && observed && stages.length >= 4);
      const failed = matching.some(stage => stage.status === "failed");
      const active = running && (observed ? matching.some(stage => stage.status === "running") || (!matching.length && index === Math.min(stages.length, 4)) : index === fallback);
      const detail = matching.at(-1)?.detail;
      return <li key={label} className={`stepper__step ${complete ? "stepper__step--complete" : ""} ${active ? "stepper__step--active" : ""} ${failed ? "stepper__step--failed" : ""}`}>
        <motion.span className="stepper__node" animate={active && !reduce ? { scale: [1, 1.1, 1], opacity: [1, 0.78, 1] } : { scale: 1, opacity: 1 }} transition={{ duration: 1.6, repeat: active && !reduce ? Infinity : 0 }}>{complete ? <Check size={15} /> : active ? <LoaderCircle size={15} /> : <Circle size={12} />}</motion.span><strong>{label}</strong><small>{failed ? "Unavailable" : complete ? "Complete" : active ? "In progress" : "Waiting"}</small>
        {detail ? <motion.span className="stepper__detail" initial={reduce ? false : { opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }}>{detail}</motion.span> : null}
      </li>;
    })}</ol>
  </section>;
}
