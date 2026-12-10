import { useState } from "react";
import type { Portfolio, ResearchRun } from "../types/contracts";
import { ApiError, api } from "../services/api";
import {
  Card,
  EmptyState,
  ErrorBox,
  Spinner,
  TableWrap,
  formatCurrency,
  formatPercent,
  formatTimestamp,
} from "../components/common";

interface Props {
  runs: ResearchRun[];
  portfolio: Portfolio | null;
  onPortfolioUpdated: (portfolio: Portfolio) => void;
}

const EXTRA_SHOCKS = [
  { label: "Sector selloff 15%", market_shock: -0.15 },
  { label: "Severe drawdown 30%", market_shock: -0.3 },
];

export function PaperPortfolio({ runs, portfolio, onPortfolioUpdated }: Props) {
  const [selectedRuns, setSelectedRuns] = useState<string[]>([]);
  const [capital, setCapital] = useState(100000);
  const [threshold, setThreshold] = useState(50);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const usableRuns = runs.filter((run) => run.observation !== null);

  function toggle(runId: string) {
    setSelectedRuns((current) =>
      current.includes(runId)
        ? current.filter((id) => id !== runId)
        : [...current, runId],
    );
  }

  async function build() {
    if (!selectedRuns.length) return;
    setBusy(true);
    setError(null);
    try {
      onPortfolioUpdated(
        await api.buildPortfolio(selectedRuns, capital, {
          max_position_weight: 0.2,
          max_sector_weight: 0.35,
          min_cash_weight: 0.1,
          drawdown_intervention: 0.1,
          long_only: true,
          min_probability: threshold / 100,
        }),
      );
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Portfolio build failed.");
    } finally {
      setBusy(false);
    }
  }

  async function stress() {
    if (!portfolio) return;
    setBusy(true);
    setError(null);
    try {
      onPortfolioUpdated(await api.stressPortfolio(portfolio.id, EXTRA_SHOCKS));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Stress test failed.");
    } finally {
      setBusy(false);
    }
  }

  async function monitor() {
    if (!portfolio) return;
    setBusy(true);
    setError(null);
    try {
      onPortfolioUpdated(await api.monitorPortfolio(portfolio.id));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Paper NAV monitoring failed.");
    } finally {
      setBusy(false);
    }
  }

  if (!usableRuns.length) {
    return (
      <EmptyState
        title="No research runs available."
        hint="Run research on one or more companies first. The portfolio allocates from forecast probabilities."
      />
    );
  }

  return (
    <div className="stack">
      <Card title="Build a paper portfolio">
        <p className="muted small">
          Allocation is deterministic: weight follows each forecast's edge over the
          inclusion threshold, then position, sector and cash limits are enforced in code.
          No language model touches these numbers. Paper only, no broker.
        </p>
        <fieldset className="run-picker">
          <legend>Include research runs</legend>
          {usableRuns.map((run) => (
            <label key={run.id} className="run-picker__item">
              <input
                type="checkbox"
                checked={selectedRuns.includes(run.id)}
                onChange={() => toggle(run.id)}
              />
              <span>
                {run.company_name ?? run.ticker} · {run.ticker} ·{" "}
                {run.forecast?.probability !== null && run.forecast?.probability !== undefined
                  ? formatPercent(run.forecast.probability, 1)
                  : "no probability"}
              </span>
            </label>
          ))}
        </fieldset>
        <div className="controls">
          <label htmlFor="capital">Virtual capital (₹)</label>
          <input
            id="capital"
            type="number"
            min={1000}
            step={1000}
            value={capital}
            onChange={(event) => setCapital(Number(event.target.value))}
          />
          <label htmlFor="threshold">Inclusion threshold (%)</label>
          <input
            id="threshold"
            type="number"
            min={1}
            max={99}
            step={1}
            value={threshold}
            onChange={(event) => setThreshold(Number(event.target.value))}
          />
          <button
            type="button"
            className="btn"
            onClick={build}
            disabled={busy || !selectedRuns.length}
          >
            {busy ? "Building…" : "Build portfolio"}
          </button>
        </div>
        <p className="muted small">
          A name is held only if its modelled probability of beating the benchmark exceeds
          the threshold. The default is 50%: a long-only book tracked against the index
          should not hold something it expects to underperform. Lowering it is allowed and
          is reported in the construction notes.
        </p>
      </Card>

      {busy ? <Spinner label="Applying constraints and stress tests…" /> : null}
      {error ? <ErrorBox message={error} /> : null}

      {portfolio ? (
        <>
          <Card title="Risk metrics">
            <button type="button" className="btn btn--small" onClick={monitor} disabled={busy}>
              Check later market close
            </button>
            <div className="metric-row">
              <div className="metric">
                <span className="metric__label">Invested</span>
                <span className="metric__value">
                  {formatPercent(portfolio.risk_metrics.gross_exposure, 1)}
                </span>
              </div>
              <div className="metric">
                <span className="metric__label">Cash</span>
                <span className="metric__value">
                  {formatPercent(portfolio.risk_metrics.cash_weight, 1)}
                </span>
              </div>
              <div className="metric">
                <span className="metric__label">Largest position</span>
                <span className="metric__value">
                  {formatPercent(portfolio.risk_metrics.largest_position_weight, 1)}
                </span>
              </div>
              <div className="metric">
                <span className="metric__label">Largest sector</span>
                <span className="metric__value">
                  {formatPercent(portfolio.risk_metrics.largest_sector_weight, 1)}
                </span>
              </div>
              <div className="metric">
                <span className="metric__label">Concentration (HHI)</span>
                <span className="metric__value">
                  {portfolio.risk_metrics.concentration_hhi.toFixed(3)}
                </span>
              </div>
            </div>
            <dl className="evidence__meta">
              <div>
                <dt>Observed drawdown</dt>
                <dd>
                  {portfolio.risk_metrics.observed_drawdown === null
                    ? "none: no later paper marks"
                    : formatPercent(portfolio.risk_metrics.observed_drawdown, 1)}
                </dd>
              </div>
              <div>
                <dt>Simulated drawdown</dt>
                <dd>{formatPercent(portfolio.risk_metrics.simulated_drawdown, 1)}</dd>
              </div>
            </dl>
            {portfolio.risk_metrics.simulated_drawdown_note ? (
              <p className="muted small">{portfolio.risk_metrics.simulated_drawdown_note}</p>
            ) : null}
            {portfolio.risk_metrics.observed_drawdown_note ? (
              <p className="muted small">{portfolio.risk_metrics.observed_drawdown_note}</p>
            ) : null}
            {portfolio.violations.length ? (
              <div className="notice notice--warn">
                <strong>Constraint findings</strong>
                <ul className="reasons">
                  {portfolio.violations.map((violation) => (
                    <li key={violation.constraint + violation.detail}>
                      [{violation.severity}] {violation.constraint}: {violation.detail}
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="muted small">
                All position, sector, cash and long-only constraints are satisfied.
              </p>
            )}
          </Card>

          <Card title="Holdings">
            {portfolio.holdings.length ? (
              <TableWrap label="Portfolio holdings, scrollable">
                <table className="table">
                  <caption className="sr-only">
                    Paper portfolio holdings with weight, value, share count, reference
                    price and modelled probability.
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Ticker</th>
                      <th scope="col">Sector</th>
                      <th scope="col">Weight</th>
                      <th scope="col">Value</th>
                      <th scope="col">Shares</th>
                      <th scope="col">Ref price</th>
                      <th scope="col">Probability</th>
                    </tr>
                  </thead>
                  <tbody>
                    {portfolio.holdings.map((holding) => (
                      <tr key={holding.ticker}>
                        <th scope="row">{holding.ticker}</th>
                        <td>{holding.sector}</td>
                        <td>{formatPercent(holding.weight, 2)}</td>
                        <td>{formatCurrency(holding.value)}</td>
                        <td>{holding.shares}</td>
                        <td>{formatCurrency(holding.reference_price)}</td>
                        <td>{formatPercent(holding.probability, 1)}</td>
                      </tr>
                    ))}
                    <tr>
                      <th scope="row">Cash</th>
                      <td>—</td>
                      <td>{formatPercent(portfolio.risk_metrics.cash_weight, 2)}</td>
                      <td>{formatCurrency(portfolio.cash)}</td>
                      <td>—</td>
                      <td>—</td>
                      <td>—</td>
                    </tr>
                  </tbody>
                </table>
              </TableWrap>
            ) : (
              <p>
                No holding met the inclusion rule, so the portfolio is fully in cash. That
                is a result, not a failure.
              </p>
            )}
            <p className="muted small">
              Capital {formatCurrency(portfolio.virtual_capital)} · as of{" "}
              {formatTimestamp(portfolio.as_of)}
            </p>
          </Card>

          <Card
            title="Stress tests"
            action={
              <button type="button" className="btn btn--small" onClick={stress} disabled={busy}>
                Run extra shocks
              </button>
            }
          >
            <TableWrap label="Stress test results, scrollable">
              <table className="table">
                <caption className="sr-only">
                  Hypothetical loss under each stress scenario, in rupees and as a share
                  of capital.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Scenario</th>
                    <th scope="col">Hypothetical loss</th>
                    <th scope="col">% of capital</th>
                  </tr>
                </thead>
                <tbody>
                  {portfolio.stress_results.map((result) => (
                    <tr key={result.label}>
                      <th scope="row">{result.label}</th>
                      <td>{formatCurrency(result.hypothetical_loss_value)}</td>
                      <td>{formatPercent(result.hypothetical_loss_pct, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
            <p className="muted small">
              Hypothetical scenario losses on current weights. These are not observed
              drawdowns and not a prediction.
            </p>
          </Card>

          <Card title="Construction notes">
            <ul className="reasons">
              {portfolio.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </Card>
        </>
      ) : null}
    </div>
  );
}
