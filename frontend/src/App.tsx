import { useCallback, useEffect, useState } from "react";
import type { CompanyInfo, HealthResponse, ResearchRun } from "./types/contracts";
import { ApiError, api } from "./services/api";
import { Disclosure, ErrorBox, Spinner } from "./components/common";
import { ResearchDashboard } from "./pages/ResearchDashboard";
import { AgentDebate } from "./pages/AgentDebate";
import { PaperPortfolio } from "./pages/PaperPortfolio";
import { ShockLab } from "./pages/ShockLab";

type Tab = "research" | "debate" | "portfolio" | "shock";

const TABS: { id: Tab; label: string }[] = [
  { id: "research", label: "Research Dashboard" },
  { id: "debate", label: "Agent Debate & Evidence" },
  { id: "portfolio", label: "Paper Portfolio" },
  { id: "shock", label: "Market Shock Lab" },
];

function HealthBanner({ health }: { health: HealthResponse }) {
  const fixture = health.agents.mode === "fixture";
  return (
    <div className={`health ${fixture ? "health--fixture" : ""}`}>
      <span>
        <strong>Market data:</strong> {health.market_data_provider}
        {health.market_data_is_realtime ? "" : " · delayed, not real-time"}
      </span>
      <span>
        <strong>News:</strong> {health.news_provider}
      </span>
      <span>
        <strong>Agents:</strong>{" "}
        {fixture ? "fixture mode (no LLM credential)" : `live · ${health.agents.model}`}
      </span>
      <span>
        <strong>Storage:</strong> {health.storage.backend}
      </span>
    </div>
  );
}

export default function App() {
  const [tab, setTab] = useState<Tab>("research");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [companies, setCompanies] = useState<CompanyInfo[]>([]);
  const [selected, setSelected] = useState("");
  const [bootError, setBootError] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);

  const [run, setRun] = useState<ResearchRun | null>(null);
  const [runs, setRuns] = useState<ResearchRun[]>([]);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  const boot = useCallback(async () => {
    setBooting(true);
    setBootError(null);
    try {
      const [healthResponse, companyList] = await Promise.all([
        api.health(),
        api.companies(),
      ]);
      setHealth(healthResponse);
      setCompanies(companyList);
      setSelected((current) => current || companyList[0]?.ticker || "");
    } catch (caught) {
      setBootError(
        caught instanceof ApiError ? caught.message : "Could not start the application.",
      );
    } finally {
      setBooting(false);
    }
  }, []);

  useEffect(() => {
    void boot();
  }, [boot]);

  const startRun = useCallback(async () => {
    if (!selected) return;
    setRunning(true);
    setRunError(null);
    try {
      const created = await api.createRun(selected);
      setRun(created);
      setRuns((current) => [created, ...current.filter((r) => r.ticker !== created.ticker)]);
    } catch (caught) {
      setRunError(
        caught instanceof ApiError ? caught.message : "The research run failed to start.",
      );
    } finally {
      setRunning(false);
    }
  }, [selected]);

  const handleRunUpdated = useCallback((updated: ResearchRun) => {
    setRun(updated);
    setRuns((current) => [
      updated,
      ...current.filter((r) => r.id !== updated.id && r.ticker !== updated.ticker),
    ]);
  }, []);

  return (
    <div className="app">
      <header className="app__header">
        <div>
          <h1>Indian Equity Research Desk</h1>
          <p className="muted small">
            Evidence-driven, citation-checked, manipulation-resistant research on NSE
            companies. PromptWaves: Signal in the Noise.
          </p>
        </div>
      </header>

      <Disclosure />

      {booting ? <Spinner label="Connecting to the research API…" /> : null}
      {bootError ? <ErrorBox message={bootError} onRetry={() => void boot()} /> : null}
      {health ? <HealthBanner health={health} /> : null}

      {!booting && !bootError ? (
        <>
          <nav className="tabs" aria-label="Views">
            {TABS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`tab ${tab === item.id ? "tab--active" : ""}`}
                aria-current={tab === item.id}
                onClick={() => setTab(item.id)}
              >
                {item.label}
              </button>
            ))}
          </nav>

          {runError ? <ErrorBox message={runError} onRetry={() => void startRun()} /> : null}
          {running ? (
            <Spinner label="Fetching market data and news, verifying sources, running the debate…" />
          ) : null}

          <main>
            {tab === "research" ? (
              <ResearchDashboard
                companies={companies}
                selected={selected}
                onSelect={setSelected}
                onRun={() => void startRun()}
                running={running}
                run={run}
              />
            ) : null}
            {tab === "debate" ? <AgentDebate run={run} /> : null}
            {tab === "portfolio" ? <PaperPortfolio runs={runs} /> : null}
            {tab === "shock" ? (
              <ShockLab run={run} onRunUpdated={handleRunUpdated} />
            ) : null}
          </main>
        </>
      ) : null}

      <footer className="app__footer">
        <p className="muted small">
          Data sources are cited on every claim. Market data is end-of-day and delayed.
          Outputs are research and education, not investment advice.
        </p>
      </footer>
    </div>
  );
}
