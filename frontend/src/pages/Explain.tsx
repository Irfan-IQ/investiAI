import { useEffect, useMemo, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { BookOpenText, Pause, Play, ShieldAlert, Square, Volume2 } from "lucide-react";
import type { ResearchRun } from "../types/contracts";
import { EmptyState, ModeBadge } from "../components/common";
import { CitationChip } from "../components/evidence";
import { GlassCard, Tooltip } from "../components/ui";

const TERMS = [
  ["Volatility", "How much a share price moves up and down. Bigger swings mean higher volatility."],
  ["Benchmark", "A comparison point. Here we compare a stock with the NIFTY 50 index over the same period."],
  ["Brier score", "A score for probability forecasts. It compares predicted chances with what happened; lower is better."],
  ["Drawdown", "How far a portfolio has fallen from its earlier highest value. A fall from ₹100,000 to ₹90,000 is a 10% drawdown."],
  ["Calibration", "A check of past forecasts: did outcomes given a 70% chance happen about 70% of the time?"],
] as const;
const splitSentences = (text: string) => text.match(/[^.!?।]+[.!?।]?/g)?.map(sentence => sentence.trim()).filter(Boolean) ?? [text];
export function Explain({ run }: { run: ResearchRun | null }) {
  const reduce = useReducedMotion();
  const [language, setLanguage] = useState<"en" | "hi">("en");
  const [speaking, setSpeaking] = useState(false);
  const [paused, setPaused] = useState(false);
  const [activeSentence, setActiveSentence] = useState(-1);
  const speechToken = useRef(0);
  const hi = run?.thesis?.beginner_explanation_hi?.trim();
  const text = language === "hi" && hi ? hi : run?.thesis?.beginner_explanation ?? "";
  const sentences = useMemo(() => splitSentences(text), [text]);
  useEffect(() => () => { speechToken.current += 1; window.speechSynthesis?.cancel(); }, []);
  function stop() { speechToken.current += 1; window.speechSynthesis?.cancel(); setSpeaking(false); setPaused(false); setActiveSentence(-1); }
  function listen() {
    if (!("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window) || !text) return;
    stop(); const token = ++speechToken.current;
    const voices = window.speechSynthesis.getVoices();
    const target = language === "hi" ? "hi-IN" : "en-IN";
    const voice = voices.find(item => item.lang.toLowerCase() === target.toLowerCase()) ?? voices.find(item => item.lang.toLowerCase().startsWith(language)) ?? null;
    setSpeaking(true);
    const speakAt = (index: number) => {
      if (token !== speechToken.current) return;
      if (index >= sentences.length) { setSpeaking(false); setActiveSentence(-1); return; }
      setActiveSentence(index);
      const utterance = new SpeechSynthesisUtterance(sentences[index]);
      utterance.lang = voice?.lang ?? target; if (voice) utterance.voice = voice;
      utterance.rate = .96;
      utterance.onend = () => speakAt(index + 1);
      utterance.onerror = () => { if (token === speechToken.current) { setSpeaking(false); setActiveSentence(-1); } };
      window.speechSynthesis.speak(utterance);
    };
    speakAt(0);
  }
  function pauseResume() { if (paused) window.speechSynthesis.resume(); else window.speechSynthesis.pause(); setPaused(!paused); }
  const evidenceById = useMemo(() => new Map((run?.evidence ?? []).map(item => [item.id, item])), [run?.evidence]);
  const citationIds = useMemo(
    () => [...new Set((run?.thesis?.supporting_claims ?? []).filter(claim => claim.validation_status === "supported").flatMap(claim => claim.evidence_ids))],
    [run?.thesis],
  );
  if (!run?.thesis) return <EmptyState title="No explanation yet." hint="Run research first to get a plain-language thesis with linked evidence." />;
  const confidence = run.confidence;
  return <div className="stack explain-screen">
    <GlassCard className="explain-hero"><BookOpenText size={25} /><div><p className="eyebrow">FIRST-TIME INVESTOR VIEW</p><h2>Research, in plain language.</h2><p>Read the case, inspect the evidence, and keep the uncertainty in view.</p></div><ModeBadge mode={run.thesis.mode} /></GlassCard>
    <GlassCard><div className="explain-heading"><div><p className="eyebrow">WHAT THIS MEANS</p><h2>{run.company_name ?? run.ticker}</h2></div><div className="explain-language" role="group" aria-label="Explanation language"><button type="button" className={language === "en" ? "active" : ""} onClick={() => { stop(); setLanguage("en"); }}>EN</button><Tooltip label={hi ? "Read the Hindi explanation" : "Hindi explainer needs a backend translation step"}><button type="button" disabled={!hi} className={language === "hi" ? "active" : ""} onClick={() => { if (hi) { stop(); setLanguage("hi"); } }}>हिन्दी</button></Tooltip></div></div><p className="explain-lead">{run.thesis.summary}</p><div className="explain-speech-text" aria-live="polite">{sentences.map((sentence, index) => <span key={`${sentence}-${index}`} className={index === activeSentence ? "explain-sentence explain-sentence--active" : "explain-sentence"}>{sentence} </span>)}</div><div className="explain-speech-controls"><button type="button" className="btn" onClick={listen} disabled={!("speechSynthesis" in window)}><Volume2 size={16} /> Listen</button>{speaking ? <><button type="button" className="btn btn--ghost" onClick={pauseResume}>{paused ? <Play size={15} /> : <Pause size={15} />}{paused ? "Resume" : "Pause"}</button><button type="button" className="btn btn--ghost" onClick={stop}><Square size={13} /> Stop</button><motion.span className="explain-wave" aria-label={paused ? "Speech paused" : "Speaking"}>{[0, 1, 2, 3, 4].map(index => <motion.i key={index} animate={reduce || paused ? { scaleY: 1 } : { scaleY: [0.5, 1.5, .65] }} transition={{ duration: .55, delay: index * .08, repeat: reduce || paused ? 0 : Infinity }} />)}</motion.span></> : null}</div><p className="muted small">Outlook: {run.thesis.outlook}</p></GlassCard>
    <div className="explain-two"><GlassCard><p className="eyebrow">WHAT COULD GO WRONG</p><h2>Reasons to stay cautious</h2>{run.thesis.key_disagreements.length ? <ul className="reasons">{run.thesis.key_disagreements.map(item => <li key={item}>{item}</li>)}</ul> : <p className="muted">No specific disagreement was recorded.</p>}{run.forecast?.limitations.length ? <ul className="reasons">{run.forecast.limitations.map(item => <li key={item}>{item}</li>)}</ul> : null}</GlassCard><GlassCard><p className="eyebrow">WHAT WE DON'T KNOW</p><h2>Uncertainty</h2><p>{run.thesis.uncertainty || "No uncertainty statement was returned."}</p><p className="muted small">Forecast method: {run.forecast?.method ?? "unavailable"}. Calibration: {run.forecast?.calibration_status ?? "unavailable"}.</p></GlassCard></div>
    <GlassCard><p className="eyebrow">WHY WE THINK SO</p><h2>Open the supporting passages</h2>{citationIds.length ? <div className="explain-citations">{citationIds.map(id => <CitationChip key={id} evidenceId={id} evidenceById={evidenceById} runId={run.id} />)}</div> : <p className="muted">No supported citation was returned. Treat the thesis as limited.</p>}<p className="muted small">Citations open the source passage, locator, retrieval time and verification reasons.</p></GlassCard>
    <GlassCard><p className="eyebrow">CONFIDENCE DIAGNOSTICS</p><h2>How much evidence is behind this?</h2>{confidence ? <><div className="explain-confidence"><span className={`explain-confidence__level explain-confidence__level--${confidence.assessment}`}>{confidence.assessment}</span><div><strong>{confidence.abstain ? "The desk abstained from a firm conclusion." : `The desk rated this research view ${confidence.assessment}.`}</strong><p>{confidence.verified_documents} verified records · {confidence.independent_publishers} independent publishers · {confidence.quarantined_items} quarantined items</p></div></div>{confidence.reasons.length ? <ul className="reasons">{confidence.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul> : null}<p className="muted small">{confidence.note}</p></> : <p className="muted">Confidence diagnostics unavailable.</p>}</GlassCard>
    <GlassCard><p className="eyebrow">PLAIN-ENGLISH GLOSSARY</p><h2>Words you may see in the research</h2><dl className="explain-glossary">{TERMS.map(([term, definition]) => <div className="explain-glossary__item" key={term}><dt>{term}</dt><dd>{definition}</dd></div>)}</dl></GlassCard>
    <div className="explain-disclosure" role="note"><ShieldAlert size={20} /><div><strong>Know the risk</strong><p>{run.disclosure || "Education, not investment advice. Paper trading only. No returns promised."} Historical probabilities and paper stress tests cannot guarantee outcomes.</p></div></div>
  </div>;
}
