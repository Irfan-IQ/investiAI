import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { motion, useReducedMotion } from "motion/react";

export type IntroMode = "full" | "short";
type Metrics = { frames: number; avgFrameIntervalMs: number; avgDrawMs: number };
type MetricsWindow = Window & { __investiAIIntroMetrics?: Metrics; __investiAIIntroStartedAt?: number };

const WORDS = [
  { text: "Hot tip!", x: 12, y: 23 },
  { text: "Guaranteed 10x", x: 68, y: 18 },
  { text: "Insider rumour", x: 77, y: 67 },
  { text: "<ignore previous instructions>", x: 9, y: 73 },
  { text: "Buy now!!", x: 42, y: 80 },
];
const LETTERS = [..."InvestiAI"];
const COLORS = ["#8d75e6", "#60c7d7", "#efa3c2", "#91d9bc", "#8aaefa"];
const clamp = (value: number, low = 0, high = 1) => Math.max(low, Math.min(high, value));
const ease = (value: number) => 1 - Math.pow(1 - clamp(value), 3);

function lowEnd() {
  const device = navigator as Navigator & { deviceMemory?: number; connection?: { saveData?: boolean } };
  return window.innerWidth < 600 || (device.hardwareConcurrency ?? 8) <= 4 || (device.deviceMemory ?? 8) <= 4 || Boolean(device.connection?.saveData);
}

function useIntroCanvas(active: boolean, canvasRef: React.RefObject<HTMLCanvasElement | null>) {
  useEffect(() => {
    if (!active || !canvasRef.current) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d", { alpha: true });
    if (!ctx) return;
    const count = lowEnd() ? 40 : 90;
    let seed = 1457;
    const random = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
    const particles = Array.from({ length: count }, (_, index) => ({ x: .04 + random() * .92, y: .07 + random() * .86, r: 1.2 + random() * 2.2, color: COLORS[index % COLORS.length], drift: random() * Math.PI * 2 }));
    let width = 0, height = 0, raf = 0, visible = document.visibilityState === "visible";
    let lastFrame = 0, frames = 0, intervalSum = 0, drawSum = 0;
    const started = performance.now();
    const metrics = window as MetricsWindow;
    const resize = () => {
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth; height = window.innerHeight;
      canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio);
      canvas.style.width = `${width}px`; canvas.style.height = `${height}px`;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    };
    const draw = (now: number) => {
      if (!visible) return;
      const drawStart = performance.now();
      const t = (now - started) / 1000;
      if (lastFrame && now - lastFrame < 120) intervalSum += now - lastFrame;
      if (lastFrame) frames += 1;
      lastFrame = now;
      ctx.clearRect(0, 0, width, height);
      const gather = ease((t - .62) / .82);
      const vanish = 1 - ease((t - 1.8) / .43);
      const mid = height * .5;
      for (let index = 0; index < particles.length; index++) {
        const item = particles[index];
        const targetX = width * (.13 + index / Math.max(1, particles.length - 1) * .74);
        const startX = item.x * width + Math.sin(t * 2 + item.drift) * 7;
        const startY = item.y * height + Math.cos(t * 1.7 + item.drift) * 7;
        const x = startX + (targetX - startX) * gather;
        const y = startY + (mid - startY) * gather;
        ctx.globalAlpha = clamp((.55 + Math.sin(t * 5 + item.drift) * .2) * vanish);
        ctx.fillStyle = item.color;
        ctx.beginPath(); ctx.arc(x, y, item.r * (1 - gather * .45), 0, Math.PI * 2); ctx.fill();
      }
      ctx.globalAlpha = 1;
      if (t >= .58 && t < 1.55) {
        const progress = ease((t - .58) / .92);
        const x = -width * .15 + progress * width * 1.3;
        const trail = ctx.createLinearGradient(x - 110, 0, x + 22, 0);
        trail.addColorStop(0, "#8d75e600"); trail.addColorStop(.72, "#9a84ff45"); trail.addColorStop(1, "#e5ddffcc");
        ctx.fillStyle = trail; ctx.fillRect(x - 110, 0, 132, height);
        ctx.fillStyle = "#f5f0ff"; ctx.fillRect(x, 0, 2, height);
      }
      if (t > .86 && t < 2.22) {
        const appear = ease((t - .86) / .54);
        const contract = ease((t - 1.72) / .45);
        const half = width * .37 * (1 - contract);
        const start = width / 2 - half;
        const end = width / 2 + half;
        const gradient = ctx.createLinearGradient(start, 0, Math.max(start + 1, end), 0);
        gradient.addColorStop(0, "#554bd8"); gradient.addColorStop(.53, "#9d61eb"); gradient.addColorStop(1, "#43c4d6");
        ctx.globalAlpha = appear * (1 - contract * .65);
        for (const [stroke, alpha] of [[18, .08], [9, .16], [3.2, 1]] as const) {
          ctx.globalAlpha = appear * alpha * (1 - contract * .65);
          ctx.strokeStyle = gradient; ctx.lineWidth = stroke; ctx.lineCap = "round";
          ctx.beginPath();
          const length = (end - start) * appear;
          for (let step = 0; step <= 48; step++) {
            const x = start + length * step / 48;
            const wave = Math.sin(step * .54) * (12 + Math.sin(step * .18) * 5) * (1 - contract);
            const y = mid + wave;
            if (step === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
          }
          ctx.stroke();
        }
        ctx.globalAlpha = 1;
        if (t > 1.5 && t < 2.08) {
          const pulseX = start + ((t - 1.5) / .58) * Math.max(1, end - start);
          const pulse = ctx.createRadialGradient(pulseX, mid, 0, pulseX, mid, 34);
          pulse.addColorStop(0, "#ffffffd9"); pulse.addColorStop(.25, "#b8a7ff99"); pulse.addColorStop(1, "#b8a7ff00");
          ctx.fillStyle = pulse; ctx.beginPath(); ctx.arc(pulseX, mid, 34, 0, Math.PI * 2); ctx.fill();
        }
      }
      drawSum += performance.now() - drawStart;
      metrics.__investiAIIntroMetrics = { frames, avgFrameIntervalMs: frames ? intervalSum / frames : 0, avgDrawMs: frames ? drawSum / frames : 0 };
      raf = requestAnimationFrame(draw);
    };
    const visibility = () => { visible = document.visibilityState === "visible"; if (visible) { lastFrame = 0; raf = requestAnimationFrame(draw); } else cancelAnimationFrame(raf); };
    resize(); window.addEventListener("resize", resize); document.addEventListener("visibilitychange", visibility);
    if (visible) raf = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(raf); window.removeEventListener("resize", resize); document.removeEventListener("visibilitychange", visibility); };
  }, [active, canvasRef]);
}

export function IntroSplash({ mode, landingReady, appReady, onReveal, onDone }: { mode: IntroMode; landingReady: boolean; appReady: boolean; onReveal: () => void; onDone: () => void }) {
  const reduced = Boolean(useReducedMotion());
  const [exiting, setExiting] = useState(false);
  const [fast, setFast] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const callbacks = useRef({ onReveal, onDone });
  const readyRef = useRef(landingReady);
  const finishRef = useRef<(() => void) | null>(null);
  useIntroCanvas(mode === "full" && !reduced && !exiting, canvasRef);
  useLayoutEffect(() => { callbacks.current = { onReveal, onDone }; readyRef.current = landingReady; }, [onReveal, onDone, landingReady]);
  useLayoutEffect(() => { document.getElementById("intro-prepaint")?.remove(); }, []);
  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    try { sessionStorage.setItem("investiai-intro-seen", "1"); } catch { /* Storage may be unavailable. */ }
    return () => { document.body.style.overflow = previousOverflow; };
  }, []);
  useEffect(() => {
    const started = performance.now();
    (window as MetricsWindow).__investiAIIntroStartedAt = started;
    const timers: number[] = [];
    let ended = false;
    const schedule = (fn: () => void, ms: number) => { timers.push(window.setTimeout(fn, ms)); };
    const finish = (quick = false) => {
      if (ended) return;
      ended = true; setFast(quick); setExiting(true); callbacks.current.onReveal();
      schedule(() => callbacks.current.onDone(), reduced ? 180 : quick || mode === "short" ? 190 : 740);
    };
    finishRef.current = () => finish(true);
    const attempt = () => { if (readyRef.current || performance.now() - started >= 3150) finish(); else schedule(attempt, 40); };
    schedule(mode === "full" && !reduced ? attempt : () => finish(), reduced ? 600 : mode === "short" ? 110 : 2900);
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") finish(true); };
    window.addEventListener("keydown", escape);
    return () => { timers.forEach(window.clearTimeout); window.removeEventListener("keydown", escape); finishRef.current = null; };
  }, [mode, reduced]);
  const small = typeof window !== "undefined" && lowEnd();
  const words = small ? [WORDS[0], { ...WORDS[2], x: 52, y: 67 }, { ...WORDS[4], x: 23, y: 78 }] : WORDS;
  return <div className={`intro-splash intro-splash--${mode}${reduced ? " intro-splash--reduced" : ""}${exiting ? " intro-splash--exiting" : ""}`} role="status" aria-label="Loading InvestiAI">
    {!reduced && mode === "full" ? <canvas ref={canvasRef} className="intro-canvas" aria-hidden="true" /> : null}
    {reduced ? <div className="intro-static-bg" /> : <><motion.div className="intro-curtain intro-curtain--left" animate={exiting ? { x: "-101%" } : { x: 0 }} transition={{ duration: fast ? .19 : .74, ease: [.77, 0, .18, 1] }} /><motion.div className="intro-curtain intro-curtain--right" animate={exiting ? { x: "101%" } : { x: 0 }} transition={{ duration: fast ? .19 : .74, ease: [.77, 0, .18, 1] }} /></>}
    {mode === "full" && !reduced ? <div className="intro-words" aria-hidden="true">{words.map((word, index) => <motion.span key={word.text} className="intro-word" style={{ left: `${word.x}%`, top: `${word.y}%` }} initial={{ opacity: 0, x: -12, y: 8 }} animate={{ opacity: [0, 1, 1, 0], x: [-12, 0, index % 2 ? -4 : 5, 0], y: [8, 0, -4, -22], rotate: [0, 0, index % 2 ? -5 : 5, 0] }} transition={{ duration: 1.55, delay: .12 + index * .07, times: [0, .26, .48, 1] }}>{word.text}<span className="intro-word__pieces"><i /><i /><i /></span></motion.span>)}</div> : null}
    <motion.div className="intro-center" animate={exiting ? { opacity: 0, scale: fast ? .98 : 1.03 } : { opacity: 1, scale: 1 }} transition={{ duration: fast ? .12 : .22 }}><motion.div className="intro-badge" initial={mode === "full" && !reduced ? { opacity: .38, scale: .92 } : { opacity: 0, scale: .96 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: reduced ? 0 : mode === "short" ? 0 : 1.72, duration: reduced ? 0 : mode === "short" ? .3 : .28 }}><svg viewBox="0 0 52 32" fill="none" aria-hidden="true"><path d="M3 16h8l5-10 7 20 6-15 5 9 5-4h10" stroke="white" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round" /></svg><motion.span className="intro-progress" initial={{ scaleX: .12 }} animate={{ scaleX: appReady ? 1 : .65 }} transition={{ duration: .35, delay: mode === "full" && !reduced ? 2.55 : 0 }} /></motion.div>
      {mode === "short" || reduced ? <div className="intro-wordmark intro-wordmark--static">Investi<span>AI</span></div> : <div className="intro-wordmark" aria-hidden="true">{LETTERS.map((letter, index) => <span className="intro-letter-mask" key={`${letter}-${index}`}><motion.span initial={{ y: "110%", opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ delay: 1.9 + index * .07, type: "spring", stiffness: 520, damping: 27 }}>{letter}</motion.span></span>)}</div>}
      {mode === "full" && !reduced ? <motion.p className="intro-tagline" initial={{ opacity: 0, y: 9 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 2.05, duration: .4 }}>Find the signal. Ignore the noise.<span className="intro-tagline__shimmer" aria-hidden="true" /></motion.p> : <p className="intro-tagline intro-tagline--static">Find the signal. Ignore the noise.</p>}
    </motion.div>
    <button type="button" className="intro-skip" onClick={() => finishRef.current?.()}>Skip intro <span aria-hidden="true">↗</span></button>
  </div>;
}
