import type { CompanyInfo, ResearchRun } from "../types/contracts";
import {
  Card,
  EmptyState,
  ModeBadge,
  formatPercent,
  formatTimestamp,
} from "../components/common";
import { ClaimList } from "../components/evidence";

interface Props {
  companies: CompanyInfo[];
  selected: string;
  onSelect: (ticker: string) => void;
  onRun: () => void;
  running: boolean;
  run: ResearchRun | null;
}

function ForecastPanel({ run }: { run: ResearchRun }) {
  const forecast = run.forecast;
  if (!forecast) {
    return <EmptyState title="No forecast was produced for this run." />;
  }
  if (!forecast.available) {
    return (
      <div className="notice notice--warn">
        <strong>Probability unavailable.</strong>
        <p>{forecast.unavailable_reason}</p>
      </div>
    );
  }
  const diagnostics = forecast.diagnostics;
  return (
    <>
      <div className="metric-row">
        <div className="metric metric--big">
          <span className="metric__label">Probability</span>
          <span className="metric__value">{formatPercent(forecast.probability, 1)}</span>
        </div>
        <div className="metric">
          <span className="metric__label">Horizon</span>
          <span className="metric__value">{forecast.horizon_trading_days} sessions</span>
        </div>
        <div className="metric">
          <span className="metric__label">Benchmark</span>
          <span className="metric__value">{forecast.benchmark}</span>
        </div>
        <div className="metric">
          <span className="metric__label">Calibration</span>
          <span className="metric__value">{forecast.calibration_status}</span>
        </div>
      </div>
      <p className="muted">
        <strong>Event:</strong> {forecast.event}
      </p>
      <p className="muted">
        <strong>Method:</strong> {forecast.method}
      </p>
      {diagnostics ? (
        <dl className="evidence__meta">
          <div>
            <dt>Sample windows</dt>
            <dd>{diagnostics.sample_size}</dd>
          </div>
          <div>
            <dt>Positive cases</dt>
            <dd>{diagnostics.positive_cases}</dd>
          </div>
          <div>
            <dt>Base rate</dt>
            <dd>{formatPercent(diagnostics.base_rate, 1)}</dd>
          </div>
          <div>
            <dt>Brier (held out)</dt>
            <dd>{diagnostics.brier_score ?? "not measured"}</dd>
          </div>
          <div>
            <dt>Baseline Brier</dt>
            <dd>{diagnostics.baseline_brier_score ?? "not measured"}</dd>
          </div>
          <div>
            <dt>Purge</dt>
            <dd>
              {diagnostics.purge_trading_days
                ? `${diagnostics.purge_trading_days} sessions`
                : "not applicable"}
            </dd>
          </div>
        </dl>
      ) : null}
      {diagnostics?.validation_scheme ? (
        <p className="muted small">{diagnostics.validation_scheme}</p>
      ) : null}
      <details>
        <summary>Limitations ({forecast.limitations.length})</summary>
        <ul className="reasons">
          {forecast.limitations.map((limitation) => (
            <li key={limitation}>{limitation}</li>
          ))}
        </ul>
      </details>
      {run.scenario ? (
        <div className="notice notice--info">
          <strong>Hypothetical scenario overlay: {run.scenario.label}</strong>
          <p>
            Statistical baseline {formatPercent(run.scenario.baseline_probability, 1)} ·
            scenario {formatPercent(run.scenario.scenario_probability, 1)}
          </p>
          <p className="small">{run.scenario.rule_applied}</p>
          <p className="small muted">{run.scenario.rationale}</p>
        </div>
      ) : null}
    </>
  );
}

export function ResearchDashboard({
  companies,
  selected,
  onSelect,
  onRun,
  running,
  run,
}: Props) {
  const evidenceById = new Map((run?.evidence ?? []).map((e) => [e.id, e]));

  return (
    <div className="stack">
      <Card title="Start research">
        <div className="controls">
          <label htmlFor="company">Company</label>
          <select
            id="company"
            value={selected}
            onChange={(event) => onSelect(event.target.value)}
            disabled={running || !companies.length}
          >
            {companies.map((company) => (
              <option key={company.ticker} value={company.ticker}>
                {company.name} ({company.ticker}) · {company.sector}
              </option>
            ))}
          </select>
          <button type="button" className="btn" onClick={onRun} disabled={running}>
            {running ? "Researching…" : "Run research"}
          </button>
        </div>
        <p className="muted small">
          End-of-day price history and attributed news only. A research run fetches live
          data each time, so it takes a few seconds.
        </p>
      </Card>

      {!run ? (
        <EmptyState
          title="No research run yet."
          hint="Pick a company and run research to see evidence, the analyst debate and a forecast."
        />
      ) : (
        <>
          <Card
            title={`${run.company_name ?? run.ticker} · run ${run.id}`}
            action={<ModeBadge mode={run.mode} />}
          >
            <div className="pipeline">
              {run.stages.map((stage) => (
                <div key={stage.name} className={`pipeline__stage pipeline__stage--${stage.status}`}>
                  <strong>{stage.name.replace(/_/g, " ")}</strong>
                  <span className="small">{stage.status}</span>
                  {stage.detail ? <span className="small muted">{stage.detail}</span> : null}
                </div>
              ))}
            </div>
            <p className="muted small">
              Status {run.status} · updated {formatTimestamp(run.updated_at)}
              {run.previous_run_id ? ` · reran from ${run.previous_run_id}` : ""}
            </p>
            {run.warnings.length ? (
              <details open>
                <summary>Run warnings ({run.warnings.length})</summary>
                <ul className="reasons">
                  {run.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              </details>
            ) : null}
          </Card>

          {run.observation ? (
            <Card title="Market observation">
              <div className="metric-row">
                <div className="metric">
                  <span className="metric__label">Last close</span>
                  <span className="metric__value">
                    ₹{run.observation.last_close.toLocaleString("en-IN")}
                  </span>
                </div>
                <div className="metric">
                  <span className="metric__label">Session</span>
                  <span className="metric__value">{run.observation.session_date}</span>
                </div>
                <div className="metric">
                  <span className="metric__label">20d return</span>
                  <span className="metric__value">{formatPercent(run.observation.return_20d)}</span>
                </div>
                <div className="metric">
                  <span className="metric__label">vs {run.observation.benchmark}</span>
                  <span className="metric__value">
                    {formatPercent(run.observation.relative_return_20d)}
                  </span>
                </div>
                <div className="metric">
                  <span className="metric__label">Volatility (ann.)</span>
                  <span className="metric__value">
                    {formatPercent(run.observation.volatility_20d_annualised)}
                  </span>
                </div>
              </div>
              <p className="muted small">{run.observation.data_note}</p>
            </Card>
          ) : null}

          <Card title="Forecast">
            <ForecastPanel run={run} />
          </Card>

          {run.thesis ? (
            <Card title="Judge thesis" action={<ModeBadge mode={run.thesis.mode} />}>
              <h3>In plain language</h3>
              <p className="beginner">{run.thesis.beginner_explanation}</p>
              <h3>Summary</h3>
              <p>{run.thesis.summary}</p>
              <h3>Outlook</h3>
              <p>{run.thesis.outlook}</p>
              <h3>Uncertainty</h3>
              <p className="muted">{run.thesis.uncertainty}</p>
              {run.thesis.key_disagreements.length ? (
                <>
                  <h3>Where the analysts disagree</h3>
                  <ul className="reasons">
                    {run.thesis.key_disagreements.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </>
              ) : null}
              <h3>Supporting claims</h3>
              <ClaimList claims={run.thesis.supporting_claims} evidenceById={evidenceById} />
            </Card>
          ) : null}
        </>
      )}
    </div>
  );
}
