import { useMemo, useState } from "react";
import { ArrowDownRight, ArrowUpRight, Minus, X } from "lucide-react";
import type { MarketObservation, ResearchRun } from "../types/contracts";
import {
  Card,
  EmptyState,
  ModeBadge,
  formatPercent,
  formatTimestamp,
} from "../components/common";
import { ClaimList } from "../components/evidence";
import { GlassCard, Pill, SignalLine, StatCount } from "../components/ui";
import { PipelineStepper } from "../components/PipelineStepper";

interface Props {
  selected: string;
  running: boolean;
  run: ResearchRun | null;
}

/**
 * Builds a five-point cumulative price path normalised to today = 100 from the
 * observation's 1/5/20/60-day returns. Each is a return against today, so the
 * historical price is `today / (1 + return)`. Missing points are skipped.
 */
function MiniSparkline({ observation }: { observation: MarketObservation }) {
  const points = useMemo(() => {
    const anchors: { label: string; daysAgo: number; ret: number | null }[] = [
      { label: "60d ago", daysAgo: 60, ret: observation.return_60d },
      { label: "20d ago", daysAgo: 20, ret: observation.return_20d },
      { label: "5d ago", daysAgo: 5, ret: observation.return_5d },
      { label: "1d ago", daysAgo: 1, ret: observation.return_1d },
      { label: "today", daysAgo: 0, ret: 0 },
    ];
    return anchors
      .filter(a => a.ret !== null)
      .map(a => ({ label: a.label, daysAgo: a.daysAgo, price: 100 / (1 + (a.ret as number)) }));
  }, [observation]);
  if (points.length < 2) return null;

  const w = 120;
  const h = 34;
  const padY = 3;
  const prices = points.map(p => p.price);
  const minP = Math.min(...prices);
  const maxP = Math.max(...prices);
  const range = Math.max(maxP - minP, 1e-9);
  const n = points.length;
  const stepX = n > 1 ? w / (n - 1) : 0;
  const coords = points.map((p, i) => [i * stepX, h - padY - ((p.price - minP) / range) * (h - padY * 2)]);
  const path = coords.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
  const areaPath = `${path} L${coords[coords.length - 1][0].toFixed(1)} ${h} L0 ${h} Z`;
  const last = coords[coords.length - 1];
  const rising = points[points.length - 1].price >= points[0].price;
  const stroke = rising ? "#087e5f" : "#b12c55";
  const fill = rising ? "rgba(8, 126, 95, .18)" : "rgba(177, 44, 85, .18)";
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className="market-sparkline"
      role="img"
      aria-label={`Price trend over ${points[0].daysAgo} trading days, ${rising ? "up" : "down"} overall`}
    >
      <path d={areaPath} fill={fill} />
      <path d={path} fill="none" stroke={stroke} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx={last[0]} cy={last[1]} r="2.2" fill={stroke} />
    </svg>
  );
}

/**
 * Says in plain words what the number is and what it is not. A probability with no
 * explanation of its method invites the reader to over-trust it.
 */
function ForecastExplanation({ run }: { run: ResearchRun }) {
  const forecast = run.forecast;
  if (!forecast?.available || forecast.probability === null) return null;

  const isBaseRate = forecast.method.startsWith("empirical_base_rate");
  const diagnostics = forecast.diagnostics;
  const percent = formatPercent(forecast.probability, 1);
  const name = run.company_name ?? run.ticker;

  return (
    <div className="explain">
      <h3>What this number means</h3>
      {isBaseRate ? (
        <p>
          Over the last {diagnostics?.sample_size ?? "many"} overlapping{" "}
          {forecast.horizon_trading_days}-session windows, {name} finished ahead of the{" "}
          {forecast.benchmark} in {diagnostics?.positive_cases ?? "some"} of them. That
          historical frequency, <strong>{percent}</strong>, is what is shown. It is a{" "}
          <strong>base rate</strong>: the same figure regardless of today's conditions.
        </p>
      ) : (
        <p>
          A logistic model reading recent relative returns and volatility puts the chance
          that {name} beats the {forecast.benchmark} over the next{" "}
          {forecast.horizon_trading_days} trading sessions at <strong>{percent}</strong>.
          It is used here only because it beat the plain historical base rate on data it
          was never trained on.
        </p>
      )}
      <p>
        {forecast.calibration_status === "backtested" ? (
          <>
            It was scored on a held-out period that comes strictly after its training
            data, with a {diagnostics?.purge_trading_days}-session gap between the two so
            the model cannot see its own answer. Brier score{" "}
            {diagnostics?.brier_score} against {diagnostics?.baseline_brier_score} for the
            base rate, where lower is better.
          </>
        ) : (
          <>
            It is marked <strong>unvalidated</strong> as a conditional prediction. The
            historical base rate can be scored on a later period, but that score does not
            establish calibration. The conditional model was not used because it was
            unavailable or did not beat the base rate on the held-out period.
          </>
        )}
      </p>
      <p className="muted">
        News and filings do not move this number. Only price history against the benchmark
        does. A verified event is reported separately as a labelled scenario, and never
        rewrites the figure above.
      </p>
    </div>
  );
}

function ForecastPanel({ run }: { run: ResearchRun }) {
  const forecast = run.forecast;
  if (!forecast) {
    return <EmptyState title="No forecast was produced for this run." />;
  }
  if (!forecast.available || forecast.probability === null) {
    return (
      <div className="notice notice--warn">
        <strong>Abstaining: {forecast.unavailable_reason ?? "A valid probability is unavailable."}</strong>
      </div>
    );
  }
  const diagnostics = forecast.diagnostics;
  const probability = forecast.probability;
  const angle = Math.max(0, Math.min(1, probability)) * 360;
  const radians = angle * Math.PI / 180;
  return (
    <>
      <div className="forecast-hero">
        <div className="forecast-gauge" role="img" aria-label={`${formatPercent(probability, 1)} probability`} style={{ background: `conic-gradient(#7155e7 0deg, #a256e8 ${angle * 0.65}deg, #45bfce ${angle}deg, #e7e5f1 ${angle}deg 360deg)` }}>
          <div className="forecast-gauge__inner"><span className="eyebrow">HISTORICAL ESTIMATE</span><strong><StatCount value={probability * 100} digits={1} suffix="%" /></strong><small>to outperform</small></div>
          <svg className="forecast-gauge__needle" viewBox="0 0 100 100" aria-hidden="true"><line x1={50 + 40 * Math.sin(radians)} y1={50 - 40 * Math.cos(radians)} x2={50 + 48 * Math.sin(radians)} y2={50 - 48 * Math.cos(radians)} stroke="#302849" strokeWidth="2.5" strokeLinecap="round" /></svg>
        </div>
        <div className="forecast-hero__copy"><p className="eyebrow">THE FORECAST</p><h3>{run.company_name ?? run.ticker} has a {formatPercent(probability, 1)} historical estimate to beat {forecast.benchmark} over {forecast.horizon_trading_days} trading days.</h3><div className="forecast-hero__badges"><Pill tone="accent">{forecast.direction}</Pill><Pill tone={forecast.calibration_status === "backtested" ? "verified" : "warn"}>{forecast.calibration_status}</Pill></div><p>{forecast.event}</p></div>
      </div>
      {diagnostics ? <div className="brier-compare"><span>Holdout Brier · lower is better</span><div><label>Model {diagnostics.model_brier_score ?? "unavailable"}</label><span className="brier-compare__track"><i style={{ width: `${Math.min(100, (diagnostics.model_brier_score ?? 0) * 200)}%` }} /></span></div><div><label>Baseline {diagnostics.baseline_brier_score ?? "unavailable"}</label><span className="brier-compare__track"><i style={{ width: `${Math.min(100, (diagnostics.baseline_brier_score ?? 0) * 200)}%` }} /></span></div><small>{diagnostics.sample_size} sample windows · {diagnostics.validation_rows ?? "unavailable"} holdout windows</small></div> : null}
      {/* The gauge above already shows the probability; the row below covers the dimensions beside it. */}
      <div className="metric-row">
        <div className="metric">
          <span className="metric__label">Horizon</span>
          <span className="metric__value">{forecast.horizon_trading_days} sessions</span>
        </div>
        <div className="metric">
          <span className="metric__label">Benchmark</span>
          <span className="metric__value">{forecast.benchmark}</span>
        </div>
        <div className="metric">
          <span className="metric__label">Direction</span>
          <span className="metric__value">{forecast.direction}</span>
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
      <ForecastExplanation run={run} />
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
            <dt>Holdout outcomes</dt>
            <dd>{diagnostics.validation_rows ?? "not measured"} windows · {formatPercent(diagnostics.validation_positive_rate, 1)} ahead</dd>
          </div>
          <div>
            <dt>Holdout mean probability</dt>
            <dd>{formatPercent(diagnostics.validation_mean_probability, 1)}</dd>
          </div>
          <div>
            <dt>Calibration gap</dt>
            <dd>{formatPercent(diagnostics.validation_calibration_gap, 1)}</dd>
          </div>
          <div>
            <dt>Historical stock vs benchmark</dt>
            <dd>{formatPercent(diagnostics.stock_lookback_return, 1)} vs {formatPercent(diagnostics.benchmark_lookback_return, 1)}</dd>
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
      {diagnostics?.uncertainty_note ? (
        <p className="muted small">{diagnostics.uncertainty_note}</p>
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
  selected,
  running,
  run,
}: Props) {
  const evidenceById = useMemo(() => new Map((run?.evidence ?? []).map((e) => [e.id, e])), [run?.evidence]);
  const [dismissed, setDismissed] = useState<{ runId: string | undefined; items: string[] }>({ runId: undefined, items: [] });
  const warnings = (run?.warnings ?? []).filter(warning => dismissed.runId !== run?.id || !dismissed.items.includes(warning));

  return (
    <div className="stack">
      <GlassCard className="desk-intro"><div><p className="eyebrow">THE RESEARCH DESK</p><h2>From market noise to a cited signal.</h2><p>Follow each source through verification, debate and a measurable forecast. Market prices are delayed, and every result carries its limits.</p></div><SignalLine className="desk-intro__line" /></GlassCard>
      {running ? <PipelineStepper stages={run?.ticker === selected ? run.stages : []} running /> : null}

      {!run && !running ? (
        <EmptyState
          title="No research run yet."
          hint="Pick a company and run research to see evidence, the analyst debate and a forecast."
        />
      ) : run ? (
        <>
          <Card
            title={run.company_name ?? run.ticker}
            subtitle={`${run.ticker} · run ${run.id}`}
            action={<ModeBadge mode={run.mode} />}
          >
            {!running ? <PipelineStepper stages={run.stages} running={false} /> : null}
            <p className="muted small">
              Status {run.status} · updated {formatTimestamp(run.updated_at)}
              {run.previous_run_id ? ` · reran from ${run.previous_run_id}` : ""}
            </p>
            {run.execution_metrics ? (
              <p className="muted small">
                Analyst conclusions: {run.execution_metrics.debate_cache_hit ? "reused from unchanged verified inputs" : run.mode === "fixture" ? "deterministic fixture" : "new model calls"}.
                Model requests this run: {run.execution_metrics.llm_requests}. Estimated tokens: {run.execution_metrics.estimated_tokens}.
              </p>
            ) : null}
            {run.confidence ? (
              <div className="confidence-panel"><div><strong>Research sufficiency</strong><Pill tone={run.confidence.abstain ? "warn" : "accent"}>{run.confidence.assessment}{run.confidence.abstain ? " · abstain" : ""}</Pill></div><div className="confidence-segments" aria-label={`Research sufficiency: ${run.confidence.assessment}`}>{Array.from({ length: 5 }, (_, index) => <span key={index} className={index < Math.min(5, Math.max(1, run.confidence!.verified_documents)) ? "confidence-segments__filled" : ""} />)}</div><p className="muted small">{run.confidence.note}</p><ul className="reasons">{run.confidence.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul></div>
            ) : null}
            {warnings.length ? <div className="warning-stack"><strong>Run warnings ({warnings.length})</strong>{warnings.map(warning => <div className="warning-stack__item" key={warning}><span>{warning}</span><button type="button" aria-label={`Dismiss warning: ${warning}`} onClick={() => setDismissed(current => ({ runId: run.id, items: current.runId === run.id ? [...current.items, warning] : [warning] }))}><X size={16} /></button></div>)}</div> : null}
            <p className="muted small">{run.disclosure}</p>
          </Card>

          {run.observation ? (
            <Card title="Market observation">
              <div className="market-head">
                <div className="market-head__price">
                  <span className="market-head__label">Last close · {run.observation.session_date}</span>
                  <strong>₹{run.observation.last_close.toLocaleString("en-IN")}</strong>
                </div>
                <MiniSparkline observation={run.observation} />
              </div>
              <div className="market-grid">
                {([
                  ["1 day", run.observation.return_1d], ["5 days", run.observation.return_5d],
                  ["20 days", run.observation.return_20d], ["60 days", run.observation.return_60d],
                  ["vs NIFTY 50", run.observation.relative_return_20d], ["20d vol · annualised", run.observation.volatility_20d_annualised],
                ] as const).map(([label, value]) => <div key={label} className="market-tile"><span className="market-tile__label">{label}</span><strong className={value === null ? "" : value > 0 ? "market-tile__positive" : value < 0 ? "market-tile__negative" : ""}>{value === null ? "unavailable" : <StatCount value={value * 100} digits={2} suffix="%" />}{value !== null ? value > 0 ? <ArrowUpRight size={15} /> : value < 0 ? <ArrowDownRight size={15} /> : <Minus size={15} /> : null}</strong></div>)}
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
              <ClaimList claims={run.thesis.supporting_claims} evidenceById={evidenceById} runId={run.id} />
            </Card>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
