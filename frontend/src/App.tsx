import { useCallback, useEffect, useState } from "react";
import type { CompanyInfo, HealthResponse, Portfolio, ResearchRun } from "./types/contracts";
import { ApiError, api } from "./services/api";
import { Disclosure, ErrorBox, Spinner } from "./components/common";
import { TabPanel, Tabs } from "./components/Tabs";
import type { TabItem } from "./components/Tabs";
import { ResearchDashboard } from "./pages/ResearchDashboard";
import { AgentDebate } from "./pages/AgentDebate";
import { PaperPortfolio } from "./pages/PaperPortfolio";
import { ShockLab } from "./pages/ShockLab";

type Tab = "research" | "debate" | "portfolio" | "shock";

const TABS: TabItem<Tab>[] = [
  { id: "research", label: "Research Dashboard" },
  { id: "debate", label: "Agent Debate & Evidence" },
  { id: "portfolio", label: "Paper Portfolio" },
  { id: "shock", label: "Market Shock Lab" },
];

/**
 * The banner states what is actually live. Agent mode is called out because fixture
 * output must never read as a model result.
 */
function HealthBanner({ health, geminiKeyPresent }: { health: HealthResponse; geminiKeyPresent: boolean }) {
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
        {geminiKeyPresent
          ? "Gemini key ready for new requests; see each run for actual model mode"
          : fixture
          ? "fixture mode · no LLM credential, analyst text is not model output"
          : `live · ${health.agents.model}`}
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
  const [geminiApiKey, setGeminiApiKey] = useState("");
  const [bootError, setBootError] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);

  const [run, setRun] = useState<ResearchRun | null>(null);
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [runs, setRuns] = useState<ResearchRun[]>([]);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");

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
    setAnnouncement(`Research started for ${selected}.`);
    try {
      const created = await api.createRun(selected, geminiApiKey.trim());
      setRun(created);
      setRuns((current) => [created, ...current.filter((r) => r.ticker !== created.ticker)]);
      setAnnouncement(
        `Research complete for ${created.company_name ?? created.ticker}. ` +
          `${created.evidence.length} verified sources, ` +
          `${created.quarantined_items.length} quarantined.`,
      );
    } catch (caught) {
      const message =
        caught instanceof ApiError ? caught.message : "The research run failed to start.";
      setRunError(message);
      setAnnouncement(`Research failed. ${message}`);
    } finally {
      setRunning(false);
    }
  }, [selected, geminiApiKey]);

  const handleRunUpdated = useCallback((updated: ResearchRun) => {
    setRun(updated);
    setRuns((current) => [
      updated,
      ...current.filter((r) => r.id !== updated.id && r.ticker !== updated.ticker),
    ]);
  }, []);

  return (
    <div className="app">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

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

      {/* Status changes are announced for users who are not watching the spinner. */}
      <p className="sr-only" role="status">
        {announcement}
      </p>

      {booting ? <Spinner label="Connecting to the research API…" /> : null}
      {bootError ? <ErrorBox message={bootError} onRetry={() => void boot()} /> : null}
      {health ? <HealthBanner health={health} geminiKeyPresent={Boolean(geminiApiKey.trim())} /> : null}

      {!booting && !bootError ? (
        <>
          <div className="controls">
            <label htmlFor="gemini-api-key">Gemini API key (optional)</label>
            <input
              id="gemini-api-key"
              type="password"
              autoComplete="off"
              value={geminiApiKey}
              onChange={(event) => setGeminiApiKey(event.target.value)}
              placeholder="Paste a Gemini API key"
            />
            <p className="muted small">
              Used for new research and shock reruns in this tab. Cleared on reload;
              sent to the backend for model calls, never saved with research results.
            </p>
          </div>
          <Tabs
            items={TABS}
            active={tab}
            onChange={setTab}
            label="Research desk views"
            idPrefix="desk"
          />

          {runError ? <ErrorBox message={runError} onRetry={() => void startRun()} /> : null}
          {running ? (
            <Spinner label="Fetching market data and news, verifying sources, running the debate…" />
          ) : null}

          <main id="main-content" aria-busy={running}>
            <TabPanel id="research" idPrefix="desk" active={tab === "research"}>
              <ResearchDashboard
                companies={companies}
                selected={selected}
                onSelect={setSelected}
                onRun={() => void startRun()}
                running={running}
                run={run}
              />
            </TabPanel>
            <TabPanel id="debate" idPrefix="desk" active={tab === "debate"}>
              <AgentDebate run={run} />
            </TabPanel>
            <TabPanel id="portfolio" idPrefix="desk" active={tab === "portfolio"}>
              <PaperPortfolio runs={runs} portfolio={portfolio} onPortfolioUpdated={setPortfolio} />
            </TabPanel>
            <TabPanel id="shock" idPrefix="desk" active={tab === "shock"}>
              <ShockLab run={run} onRunUpdated={handleRunUpdated} geminiApiKey={geminiApiKey.trim()}
                portfolio={portfolio} onPortfolioUpdated={setPortfolio} />
            </TabPanel>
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
