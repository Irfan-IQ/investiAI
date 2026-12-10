import { useEffect, useMemo, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { Activity, BookOpenText, FlaskConical, Home, LayoutDashboard, Search, ShieldX, Wallet, X } from "lucide-react";

export type Destination = "landing" | "research" | "debate" | "shock" | "portfolio" | "explain" | "rejected";
const COMMANDS = [
  { label: "Landing page", hint: "Go to the introduction", id: "landing" as Destination, icon: Home },
  { label: "Research desk", hint: "View the current research run", id: "research" as Destination, icon: LayoutDashboard },
  { label: "Debate arena", hint: "Read Bull, Bear, Quant and Judge", id: "debate" as Destination, icon: Activity },
  { label: "Market Shock Lab", hint: "Inject and verify a feed item", id: "shock" as Destination, icon: FlaskConical },
  { label: "Paper portfolio", hint: "Build and stress a paper book", id: "portfolio" as Destination, icon: Wallet },
  { label: "Explain", hint: "Plain-language thesis and voice", id: "explain" as Destination, icon: BookOpenText },
  { label: "Rejected Sources", hint: "Inspect quarantine decisions", id: "rejected" as Destination, icon: ShieldX },
];
export function CommandPalette({ open, onClose, onNavigate, onRun }: { open: boolean; onClose: () => void; onNavigate: (id: Destination) => void; onRun: () => void }) {
  const [query, setQuery] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  const matches = useMemo(() => COMMANDS.filter(item => `${item.label} ${item.hint}`.toLowerCase().includes(query.toLowerCase())), [query]);
  useEffect(() => { if (!open) return; const previous = document.activeElement as HTMLElement | null; input.current?.focus(); const key = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); if (event.key !== "Tab") return; const items = Array.from(panel.current?.querySelectorAll<HTMLElement>('button:not([disabled]),input:not([disabled])') ?? []); const first = items[0], last = items.at(-1); if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); } else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); } }; document.addEventListener("keydown", key); return () => { document.removeEventListener("keydown", key); previous?.focus(); }; }, [open, onClose]);
  if (!open) return null;
  return <div className="command-root"><button type="button" className="command-scrim" onClick={onClose} aria-label="Close command palette" /><motion.div ref={panel} role="dialog" aria-modal="true" aria-label="Command palette" className="command-panel" initial={reduce ? false : { opacity: 0, y: -15, scale: .97 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ duration: .18 }}><div className="command-search"><Search size={18} /><input ref={input} type="search" placeholder="Search screens or actions…" value={query} onChange={event => setQuery(event.target.value)} onKeyDown={event => { if (event.key === "Enter" && matches[0]) { onNavigate(matches[0].id); onClose(); } }} aria-label="Search commands" /><button type="button" onClick={onClose} aria-label="Close"><X size={17} /></button></div><div className="command-results">{matches.map(item => { const Icon = item.icon; return <button type="button" key={item.id} onClick={() => { onNavigate(item.id); onClose(); }}><Icon size={18} /><span><strong>{item.label}</strong><small>{item.hint}</small></span></button>; })}{"run research".includes(query.toLowerCase()) ? <button type="button" onClick={() => { onRun(); onClose(); }}><Search size={18} /><span><strong>Run research</strong><small>Start a new run for the selected company</small></span></button> : null}{!matches.length && !"run research".includes(query.toLowerCase()) ? <p>No matching action.</p> : null}</div><p className="command-hint">Enter to open first match · Esc to close</p></motion.div></div>;
}
