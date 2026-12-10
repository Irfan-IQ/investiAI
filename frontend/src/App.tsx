import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { motion, useReducedMotion } from "motion/react";
import { Activity, BookOpenText, FlaskConical, Home, LayoutDashboard, Moon, Search, Settings2, ShieldAlert, Sun, Wallet } from "lucide-react";
import type { CompanyInfo, HealthResponse, Portfolio, ResearchRun } from "./types/contracts";
import { ApiError, api, isDemoMode } from "./services/api";
import { ErrorBox, Spinner } from "./components/common";
import { Drawer, GradientButton, Pill, SignalLine, Tooltip } from "./components/ui";
import { CommandPalette } from "./components/CommandPalette";
import { IntroSplash } from "./components/IntroSplash";
import { ToastStack, useToasts } from "./components/Toasts";
import type { IntroMode } from "./components/IntroSplash";
import type { Destination } from "./components/CommandPalette";
import { QuarantineList } from "./components/evidence";
import { ResearchDashboard } from "./pages/ResearchDashboard";
import { AgentDebate } from "./pages/AgentDebate";
import { ShockLab } from "./pages/ShockLab";
import { Explain } from "./pages/Explain";
import { RejectedSources } from "./pages/RejectedSources";

const Landing = lazy(() => import("./pages/Landing").then(module => ({ default: module.Landing })));
const PaperPortfolio = lazy(() => import("./pages/PaperPortfolio").then(module => ({ default: module.PaperPortfolio })));
function introMode(): IntroMode {
  return "full";
}

type Theme = "light" | "dark";
function initialTheme(): Theme {
  try {
    const stored = localStorage.getItem("investiai-theme");
    if (stored === "light" || stored === "dark") return stored;
  } catch { /* storage blocked */ }
  if (typeof document !== "undefined") {
    const attr = document.documentElement.getAttribute("data-theme");
    if (attr === "dark" || attr === "light") return attr;
  }
  return "dark";
}
function ThemeToggle({ theme, onToggle }: { theme: Theme; onToggle: () => void }) {
  const dark = theme === "dark";
  return (
    <button
      type="button"
      className="theme-toggle"
      onClick={onToggle}
      aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
      aria-pressed={dark}
      title={dark ? "Switch to light theme" : "Switch to dark theme"}
    >
      <span className="theme-toggle__icon" aria-hidden="true">
        {dark ? <Moon size={14} /> : <Sun size={14} />}
      </span>
      <span className="theme-toggle__label">{dark ? "Dark" : "Light"}</span>
      <span className="theme-toggle__icon" aria-hidden="true">
        {dark ? <Sun size={13} /> : <Moon size={13} />}
      </span>
    </button>
  );
}

type Tab = "research" | "debate" | "shock" | "portfolio" | "explain" | "rejected";
const NAV: { id: Tab; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "research", label: "Research", icon: LayoutDashboard },
  { id: "debate", label: "Debate", icon: Activity },
  { id: "shock", label: "Shock Lab", icon: FlaskConical },
  { id: "portfolio", label: "Portfolio", icon: Wallet },
  { id: "explain", label: "Explain", icon: BookOpenText },
  { id: "rejected", label: "Rejected Sources", icon: ShieldAlert },
];

function CompanyPicker({ companies, selected, onSelect, onDiscover, disabled }: { companies: CompanyInfo[]; selected: string; onSelect: (ticker: string) => void; onDiscover: (items: CompanyInfo[]) => void; disabled: boolean }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [sector, setSector] = useState("All");
  const [remoteMatches, setRemoteMatches] = useState<CompanyInfo[]>([]);
  const [searching, setSearching] = useState(false);
  useEffect(() => {
    const trimmed = query.trim();
    if (!open || trimmed.length < 2) return;
    let active = true;
    const timer = window.setTimeout(async () => {
      if (active) setSearching(true);
      try {
        const found = await api.companies(trimmed);
        if (active) { setRemoteMatches(found); onDiscover(found); }
      } catch {
        if (active) setRemoteMatches([]);
      } finally {
        if (active) setSearching(false);
      }
    }, 250);
    return () => { active = false; window.clearTimeout(timer); };
  }, [open, query, onDiscover]);
  const pool = useMemo(() => {
    const seen = new Set(companies.map(c => c.ticker));
    return [...companies, ...remoteMatches.filter(c => !seen.has(c.ticker))];
  }, [companies, remoteMatches]);
  const sectors = useMemo(() => ["All", ...new Set(pool.map(c => c.sector))], [pool]);
  const matches = pool.filter(c => (sector === "All" || c.sector === sector) && `${c.name} ${c.ticker}`.toLowerCase().includes(query.toLowerCase()));
  const current = pool.find(c => c.ticker === selected);
  return <div className="company-picker">
    <button type="button" className="company-picker__trigger" aria-expanded={open} aria-controls="company-options" onClick={() => setOpen(value => !value)} disabled={disabled}>
      <span className="company-picker__logo">{current?.ticker.slice(0, 1) ?? "?"}</span><span><strong>{current?.name ?? "Choose a company"}</strong><small>{selected || "NSE / BSE"} · {current?.sector ?? "sector unavailable"}</small></span><span aria-hidden="true">⌄</span>
    </button>
    {open ? <div id="company-options" className="company-picker__menu">
      <label className="sr-only" htmlFor="company-search">Search companies</label>
      <div className="company-picker__search"><Search size={16} /><input id="company-search" autoFocus value={query} onChange={event => setQuery(event.target.value)} placeholder="Search any NSE/BSE name or ticker" /></div>
      <div className="sector-chips" aria-label="Filter by sector">{sectors.map(item => <button key={item} type="button" className={item === sector ? "sector-chip sector-chip--active" : "sector-chip"} onClick={() => setSector(item)}>{item}</button>)}</div>
      <div className="company-picker__options">{searching && !matches.length ? <p className="muted small">Searching NSE/BSE companies…</p> : null}{matches.map(company => <button key={company.ticker} type="button" onClick={() => { onSelect(company.ticker); setOpen(false); setQuery(""); }}><strong>{company.name}</strong><small>{company.ticker} · {company.sector}</small></button>)}{!searching && !matches.length ? <p>No matching company.</p> : null}</div>
    </div> : null}
  </div>;
}

export default function App() {
  const [tab, setTab] = useState<Tab | "landing">("landing");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [companies, setCompanies] = useState<CompanyInfo[]>([]);
  const [selected, setSelected] = useState("");
  const [geminiApiKey, setGeminiApiKey] = useState("");
  const [bootError, setBootError] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);
  const [run, setRun] = useState<ResearchRun | null>(null);
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [runs, setRuns] = useState<ResearchRun[]>([]);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const { toasts, pushToast, dismissToast } = useToasts();
  const [demo, setDemo] = useState(isDemoMode());
  const [rejectedOpen, setRejectedOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [openingMode] = useState<IntroMode>(introMode);
  const [introVisible, setIntroVisible] = useState(true);
  const [landingReady, setLandingReady] = useState(false);
  const [landingRevealing, setLandingRevealing] = useState(false);
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const reduce = useReducedMotion();

  useEffect(() => {
    const root = document.documentElement;
    root.classList.add("theme-switching");
    root.setAttribute("data-theme", theme);
    try { localStorage.setItem("investiai-theme", theme); } catch { /* storage blocked */ }
    const timer = window.setTimeout(() => root.classList.remove("theme-switching"), 60);
    return () => window.clearTimeout(timer);
  }, [theme]);
  const toggleTheme = useCallback(() => setTheme(current => current === "dark" ? "light" : "dark"), []);

  useEffect(() => {
    const update = () => {
      setDemo(true);
      void import("./services/mocks").then(({ demoHealth, demoCompanies }) => {
        setHealth(demoHealth);
        setCompanies(demoCompanies);
      });
    };
    window.addEventListener("investiai:demo-mode", update);
    return () => window.removeEventListener("investiai:demo-mode", update);
  }, []);
  const boot = useCallback(async () => {
    setBooting(true); setBootError(null);
    try { const [status, list] = await Promise.all([api.health(), api.companies()]); setHealth(status); setCompanies(list); setSelected(current => current || list[0]?.ticker || ""); }
    catch (caught) { setBootError(caught instanceof ApiError ? caught.message : "Could not start the application."); }
    finally { setBooting(false); }
  }, []);
  useEffect(() => { const timer = window.setTimeout(() => void boot(), 0); return () => window.clearTimeout(timer); }, [boot]);
  // Poll checkpointed runs during the pending POST. Mock mode exposes the same stages.
  useEffect(() => {
    if (!running) return;
    let active = true;
    const poll = async () => { try { const found = (await api.listRuns()).find(item => item.ticker === selected); if (found && active) { const latest = await api.getRun(found.id); if (active) setRun(latest); } } catch { /* keep pending UI */ } };
    void poll(); const timer = window.setInterval(() => void poll(), 650);
    return () => { active = false; window.clearInterval(timer); };
  }, [running, selected]);
  const startRun = useCallback(async () => {
    if (!selected) return;
    setRunning(true); setRunError(null); setTab("research");
    pushToast({ tone: "info", title: "Research started", message: `Fetching evidence and running the debate for ${selected}.`, durationMs: 3200 });
    try {
      const created = await api.createRun(selected, geminiApiKey.trim());
      setRun(created);
      setRuns(current => [created, ...current.filter(item => item.id !== created.id && item.ticker !== created.ticker)]);
      pushToast({
        tone: "success",
        title: "Research complete",
        message: `${created.company_name ?? created.ticker}: ${created.evidence.length} verified sources, ${created.quarantined_items.length} quarantined.`,
      });
    } catch (caught) {
      const message = caught instanceof ApiError ? caught.message : "The research run failed to start.";
      setRunError(message);
      pushToast({ tone: "error", title: "Research failed", message, durationMs: 7000 });
    } finally {
      setRunning(false);
    }
  }, [selected, geminiApiKey, pushToast]);
  const handleRunUpdated = useCallback((updated: ResearchRun) => {
    setRun(updated);
    setRuns(current => [updated, ...current.filter(item => item.id !== updated.id && item.ticker !== updated.ticker)]);
    pushToast({
      tone: "info",
      title: "Shock analysis complete",
      message: `${updated.company_name ?? updated.ticker}: ${updated.quarantined_items.length} items quarantined.`,
    });
  }, [pushToast]);
  useEffect(() => { const key = (event: KeyboardEvent) => { if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") { event.preventDefault(); setPaletteOpen(value => !value); } }; window.addEventListener("keydown", key); return () => window.removeEventListener("keydown", key); }, []);
  const mergeDiscoveredCompanies = useCallback((found: CompanyInfo[]) => {
    if (!found.length) return;
    setCompanies(current => {
      const seen = new Set(current.map(c => c.ticker));
      const additions = found.filter(c => !seen.has(c.ticker));
      return additions.length ? [...current, ...additions] : current;
    });
  }, []);
  const navigate = (destination: Destination) => setTab(destination);
  const rejectedCount = run?.quarantined_items.length ?? 0;
  const metrics = run?.execution_metrics;
  if (tab === "landing") return <><div className="intro-landing-viewport"><div className={introVisible ? landingRevealing ? "intro-landing intro-landing--revealing" : "intro-landing intro-landing--pending" : "intro-landing"}><Suspense fallback={<div className="landing-loading" role="status"><SignalLine />Loading the research desk…</div>}><Landing companies={companies} demo={demo} theme={theme} onToggleTheme={toggleTheme} reveal={landingRevealing || !introVisible} onReady={() => setLandingReady(true)} onStart={() => setTab("research")} onShock={() => setTab("shock")} /></Suspense>{bootError ? <div className="landing-boot-error"><ErrorBox message={bootError} onRetry={() => void boot()} /></div> : null}</div></div>{introVisible ? <IntroSplash mode={openingMode} landingReady={landingReady} appReady={landingReady && !booting && !bootError} onReveal={() => setLandingRevealing(true)} onDone={() => setIntroVisible(false)} /> : null}<CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} onNavigate={navigate} onRun={() => void startRun()} /></>;
  return <div className="aurora-app">
    <a className="skip-link" href="#main-content">Skip to main content</a>
    <motion.div className="ambient-orb ambient-orb--one" aria-hidden="true" animate={reduce ? undefined : { x: [0, 45, 0], y: [0, -32, 0] }} transition={{ duration: 36, repeat: Infinity, ease: "easeInOut" }} />
    <motion.div className="ambient-orb ambient-orb--two" aria-hidden="true" animate={reduce ? undefined : { x: [0, -38, 0], y: [0, 28, 0] }} transition={{ duration: 40, repeat: Infinity, ease: "easeInOut" }} />
    <div className="disclaimer-ribbon" role="note">Education, not investment advice. Paper trading only. No returns promised.</div>
    <aside className="rail" aria-label="Main navigation"><button type="button" className="rail__brand" aria-label="Go to home page" onClick={() => setTab("landing")}><span className="rail__mark"><SignalLine /></span><span><strong>Investi<span>AI</span></strong><small>SIGNAL IN THE NOISE</small></span></button><div className="rail__section">WORKSPACE</div>
      <nav className="rail__nav">{NAV.map(item => { const Icon = item.icon; return <button key={item.id} type="button" className={tab === item.id ? "rail__item rail__item--active" : "rail__item"} aria-current={tab === item.id ? "page" : undefined} onClick={() => setTab(item.id)}><Icon size={19} strokeWidth={1.9} /><span>{item.label}</span>{item.id === "rejected" && rejectedCount ? <em>{rejectedCount}</em> : null}</button>; })}</nav>
      <div className="rail__bottom"><Pill tone={health?.agents.mode === "live" ? "verified" : "neutral"} dot>{health?.agents.mode === "live" ? "Live agents" : "Research desk"}</Pill><ThemeToggle theme={theme} onToggle={toggleTheme} /><small>Indian equity research · paper only</small></div></aside>
    <div className="workspace"><header className="topbar"><button type="button" className="topbar__home" aria-label="Go to home page" onClick={() => setTab("landing")}><Home size={20} /><span>Home</span></button><div className="topbar__intro"><p className="eyebrow">RESEARCH WORKSPACE / {NAV.find(item => item.id === tab)?.label.toUpperCase()}</p><h1>{tab === "research" ? "Research desk" : NAV.find(item => item.id === tab)?.label}</h1></div>
      <div className="topbar__actions"><CompanyPicker companies={companies} selected={selected} onSelect={setSelected} onDiscover={mergeDiscoveredCompanies} disabled={running} /><GradientButton onClick={() => void startRun()} disabled={running || !selected}>{running ? "Researching…" : "Run research"}</GradientButton><button type="button" className="icon-button" aria-label="Model key settings" aria-expanded={settingsOpen} onClick={() => setSettingsOpen(value => !value)}><Settings2 size={19} /></button></div>
      {settingsOpen ? <div className="settings-popover"><label htmlFor="gemini-api-key">Gemini API key (optional)</label><input id="gemini-api-key" type="password" autoComplete="off" value={geminiApiKey} onChange={event => setGeminiApiKey(event.target.value)} placeholder="Paste a Gemini API key" /><p>Held in this tab only. Sent for new research and shock reruns; cleared on reload.</p></div> : null}</header>
      <div className="status-strip">{run?.mode === "live" ? <Pill tone="verified" dot>LIVE MODEL</Pill> : null}<Pill>Delayed data, not real-time</Pill><Pill>{health?.storage.backend ?? "Storage unavailable"}</Pill>{metrics ? <Tooltip label={metrics.note}><Pill tone="accent">{metrics.elapsed_ms} ms · {metrics.llm_requests} calls · ~{metrics.estimated_tokens} tokens{metrics.debate_cache_hit ? " · cache hit" : ""}</Pill></Tooltip> : null}</div>
      {booting ? <Spinner label="Connecting to the research API…" /> : null}{bootError ? <ErrorBox message={bootError} onRetry={() => void boot()} /> : null}{runError ? <ErrorBox message={runError} onRetry={() => void startRun()} /> : null}
      <main id="main-content" aria-busy={running} className="workspace__main"><motion.div key={tab} initial={reduce ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: reduce ? 0 : 0.24 }}>
        {tab === "research" ? <ResearchDashboard selected={selected} running={running} run={run} /> : null}
        {tab === "debate" ? <AgentDebate run={run} /> : null}
        {tab === "shock" ? <ShockLab run={run} onRunUpdated={handleRunUpdated} geminiApiKey={geminiApiKey.trim()} portfolio={portfolio} onPortfolioUpdated={setPortfolio} /> : null}
        {tab === "portfolio" ? <Suspense fallback={<div className="portfolio-loading" role="status"><SignalLine />Loading portfolio charts…</div>}><PaperPortfolio runs={runs} portfolio={portfolio} onPortfolioUpdated={setPortfolio} onOpenRun={source => { setRun(source); setTab("research"); }} /></Suspense> : null}
        {tab === "explain" ? <Explain run={run} /> : null}
        {tab === "rejected" ? <RejectedSources run={run} /> : null}
      </motion.div></main><footer className="workspace__footer">{run?.disclosure ?? "Education, not investment advice. Paper trading only. No returns promised."}</footer></div>
    <button type="button" className={rejectedCount ? "rejected-float rejected-float--active" : "rejected-float"} onClick={() => setRejectedOpen(true)} aria-label={`Open rejected sources, ${rejectedCount} items`}><ShieldAlert size={17} /> Rejected Sources <motion.span key={rejectedCount} className="rejected-float__count" initial={reduce ? false : { scale: 1.35, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: "spring", stiffness: 450, damping: 20 }}>{rejectedCount}</motion.span></button>
    <Drawer open={rejectedOpen} onClose={() => setRejectedOpen(false)} title={`Rejected Sources (${rejectedCount})`}><p className="muted small">These inputs never entered the trusted analyst context.</p><QuarantineList items={run?.quarantined_items ?? []} /></Drawer>
    <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} onNavigate={navigate} onRun={() => void startRun()} />
    <ToastStack toasts={toasts} onDismiss={dismissToast} />
  </div>;
}
