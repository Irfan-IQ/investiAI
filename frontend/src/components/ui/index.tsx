import { useEffect, useId, useRef, useState } from "react";
import type { ReactNode } from "react";
import { AnimatePresence, animate, motion, useMotionValue, useMotionValueEvent, useReducedMotion } from "motion/react";
import type { HTMLMotionProps } from "motion/react";
import clsx from "clsx";
import { X } from "lucide-react";

export function GlassCard({ children, className = "", glow = true }: { children: ReactNode; className?: string; glow?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  return <div ref={ref} className={clsx("glass-card", className)} onPointerMove={glow ? event => {
    const bounds = ref.current?.getBoundingClientRect();
    if (!bounds || !ref.current) return;
    ref.current.style.setProperty("--pointer-x", `${event.clientX - bounds.left}px`);
    ref.current.style.setProperty("--pointer-y", `${event.clientY - bounds.top}px`);
  } : undefined}>{children}</div>;
}

export function GradientButton({ children, className, ...props }: Omit<HTMLMotionProps<"button">, "children"> & { children: ReactNode }) {
  const reduce = useReducedMotion();
  const [ripples, setRipples] = useState<number[]>([]);
  const [magnet, setMagnet] = useState({ x: 0, y: 0 });
  return <motion.button type="button" {...props} className={clsx("gradient-button", className)} animate={reduce ? undefined : magnet} transition={{ type: "spring", stiffness: 350, damping: 25 }} whileHover={reduce ? undefined : { scale: 1.025 }} whileTap={reduce ? undefined : { scale: 0.97 }} onPointerMove={event => {
    if (!reduce) { const box = event.currentTarget.getBoundingClientRect(); setMagnet({ x: (event.clientX - box.left - box.width / 2) * 0.045, y: (event.clientY - box.top - box.height / 2) * 0.08 }); }
    props.onPointerMove?.(event);
  }} onPointerLeave={event => { setMagnet({ x: 0, y: 0 }); props.onPointerLeave?.(event); }} onPointerDown={event => {
    if (!reduce) setRipples(current => [...current, Date.now()]);
    props.onPointerDown?.(event);
  }}>
    <span className="gradient-button__content">{children}</span>
    <AnimatePresence>{ripples.map(id => <motion.span key={id} className="gradient-button__ripple" initial={{ scale: 0, opacity: 0.35 }} animate={{ scale: 4, opacity: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.6 }} onAnimationComplete={() => setRipples(current => current.filter(value => value !== id))} />)}</AnimatePresence>
  </motion.button>;
}

export function Pill({ children, tone = "neutral", dot = false, className = "" }: { children: ReactNode; tone?: "neutral" | "verified" | "warn" | "bad" | "accent"; dot?: boolean; className?: string }) {
  return <span className={clsx("ui-pill", `ui-pill--${tone}`, dot && "ui-pill--has-dot", className)}>
    {dot ? <span className="ui-pill__dot" aria-hidden="true" /> : null}
    {children}
  </span>;
}

export function StatCount({ value, digits = 0, suffix = "", prefix = "" }: { value: number | null; digits?: number; suffix?: string; prefix?: string }) {
  const reduce = useReducedMotion();
  const [shown, setShown] = useState(reduce ? value ?? 0 : 0);
  const motionValue = useMotionValue(0);
  useMotionValueEvent(motionValue, "change", setShown);
  useEffect(() => {
    if (value === null) return;
    if (reduce) { motionValue.set(value); return; }
    const controls = animate(motionValue, value, { duration: 0.85, ease: "easeOut" });
    return () => controls.stop();
  }, [value, reduce, motionValue]);
  if (value === null) return <span>unavailable</span>;
  return <span className="mono tabular-nums">{prefix}{shown.toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits })}{suffix}</span>;
}

export function Skeleton({ className = "" }: { className?: string }) {
  const reduce = useReducedMotion();
  return <span className={clsx("ui-skeleton", className)} aria-hidden="true"><motion.span className="ui-skeleton__sheen" animate={reduce ? undefined : { x: ["-100%", "100%"] }} transition={{ duration: 1.5, repeat: Infinity, ease: "linear" }} /></span>;
}
export function Stamp({ children, tone = "warn" }: { children: ReactNode; tone?: "warn" | "bad" | "verified" }) {
  const reduce = useReducedMotion();
  return <motion.span className={clsx("ui-stamp", `ui-stamp--${tone}`)} initial={reduce ? false : { scale: 1.7, opacity: 0, rotate: -7 }} animate={{ scale: 1, opacity: 1, rotate: 0 }} transition={{ type: "spring", stiffness: 500, damping: 19 }}>{children}</motion.span>;
}
export function SignalLine({ className = "", animated = false, loop = false }: { className?: string; animated?: boolean; loop?: boolean }) {
  const reduce = useReducedMotion();
  return <svg className={clsx("signal-line", className)} viewBox="0 0 480 52" fill="none" role="img" aria-label="Noise resolving into a clear signal">
    <defs><linearGradient id="signal-gradient"><stop stopColor="#7451e8" /><stop offset=".58" stopColor="#9f5ff1" /><stop offset="1" stopColor="#38bfd4" /></linearGradient></defs>
    <motion.path d="M2 26 L14 17 L23 36 L32 9 L44 40 L55 21 L66 30 L77 7 L90 45 L101 20 L114 30 L128 16 L141 34 Q160 12 180 26 T220 26 Q242 9 264 26 T308 26 Q330 12 352 26 T396 26 Q419 15 441 26 T478 26" stroke="url(#signal-gradient)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" initial={animated && !reduce ? { pathLength: 0, opacity: 0 } : false} animate={loop && !reduce ? { pathLength: [0, 1, 1], opacity: [0, 1, .8] } : { pathLength: 1, opacity: 1 }} transition={{ duration: loop ? 2.5 : animated ? .75 : 0, repeat: loop && !reduce ? Infinity : 0, repeatDelay: loop ? .5 : 0 }} />
  </svg>;
}

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const titleId = useId();
  const closeRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      if (event.key !== "Tab") return;
      const items = Array.from(panelRef.current?.querySelectorAll<HTMLElement>('button:not([disabled]),a[href],input:not([disabled]),[tabindex]:not([tabindex="-1"])') ?? []);
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); previous?.focus(); };
  }, [open, onClose]);
  const reduce = useReducedMotion();
  return <AnimatePresence>{open ? <div className="drawer-root">
    <motion.button type="button" className="drawer-scrim" aria-label={`Close ${title}`} onClick={onClose} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
    <motion.aside ref={panelRef} role="dialog" aria-modal="true" aria-labelledby={titleId} className="drawer-panel" initial={reduce ? false : { x: "100%", opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={reduce ? { opacity: 1 } : { x: "100%", opacity: 0 }} transition={{ duration: reduce ? 0 : 0.24 }}>
      <div className="drawer-header"><h2 id={titleId}>{title}</h2><button ref={closeRef} type="button" aria-label="Close drawer" className="icon-button" onClick={onClose}><X size={20} /></button></div>
      <div className="drawer-content">{children}</div>
    </motion.aside>
  </div> : null}</AnimatePresence>;
}

export function Tooltip({ label, children }: { label: string; children: ReactNode }) { return <span className="ui-tooltip" tabIndex={0} aria-label={label}>{children}<span role="tooltip" className="ui-tooltip__bubble">{label}</span></span>; }
