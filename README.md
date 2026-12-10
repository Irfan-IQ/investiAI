# Indian Equity Research Desk

An evidence-driven, citation-checked, manipulation-resistant AI research desk for NSE-listed
companies. Built for **PromptWaves** (problem statement: *Signal in the Noise*).

> **Educational research and paper trading only. This is not investment advice.** No real
> trade is placed, no brokerage is connected, and no return is promised. Probabilities are
> historical frequencies with documented limitations.

---

## What it does

For a chosen NSE company it will:

1. Fetch end-of-day price history for the stock and the NIFTY 50 benchmark, and derive
   returns, relative return and realised volatility.
2. Fetch recent attributed news, then **verify or quarantine** every document: prompt
   injection, promotional hype, unsourced rumour, syndicated duplicates, unknown
   publishers and uncorroborated allegations are all excluded from analyst context.
3. Run **Bull, Bear and Quant** analysts in parallel on trusted evidence only, then one
   bounded cross-examination round, then a separate **Judge** that writes the thesis.
4. **Validate every claim** against the evidence set: unknown evidence IDs, passages that
   do not discuss the claim, and numbers absent from the cited passage are rejected rather
   than published as fact.
5. Produce a **measurable probability** that the stock beats the benchmark over the next 20
   trading sessions, with sample size, Brier score and limitations — or an explicit
   *unavailable* status when history is too short.
6. Build a **paper portfolio** under deterministic position, sector, cash and drawdown
   constraints, with stress tests.
7. Accept an **arbitrary injected feed item** from a judge, verify it independently, re-run
   the research and show a before/after audit trail.

---

## Quick start

Two terminals. Python 3.11+ and Node 20+.

**Backend**

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

**Frontend**

```bash
cd frontend
npm install
npm run dev
```

Open the URL Vite prints (usually http://localhost:5173). The API is at
http://127.0.0.1:8000, with interactive docs at http://127.0.0.1:8000/docs.

If port 8000 is taken, run the backend on another port and point the frontend at it:

```bash
echo "VITE_API_BASE_URL=http://127.0.0.1:8010" > frontend/.env.local
```

No API key is required to run the whole flow. See **Fixture mode** below for what that
changes.

For the Aurora Signal frontend walkthrough without a backend, set
`VITE_USE_MOCKS=true` in `frontend/.env.local` and restart Vite. The UI also switches
to demo data when the API cannot be reached. This mode is visibly labelled **Demo
data**; its passages, prices, probabilities and portfolio are fictional fixtures, not
live observations or real citations. The fixture research POST simulates stage
progress for roughly two seconds. Desktop and 375px mobile QA captures are in
`frontend/screenshots/`.

The frontend opens on a landing page, then provides Research Desk, Debate Arena
(including an evidence graph), Market Shock Lab, Paper Portfolio, Explain, and
Rejected Sources screens. `Cmd/Ctrl+K` opens screen navigation. For an explicit
browser-only demo, use `?demo=1` or set `VITE_USE_MOCKS=true`; neither mode calls
live providers. The Explain screen uses browser speech synthesis when available.
Hindi remains disabled until the API supplies `beginner_explanation_hi`.

---

## Demo script

1. **Research Dashboard** — pick a company, press *Run research*. Watch the five pipeline
   stages, the market observation, and the forecast with its diagnostics.
2. **Agent Debate & Evidence** — read the three analyst reports. Click any `cite ev_…`
   chip to open the exact source passage, publisher, timestamps and content hash. Scroll
   to *Rejected and quarantined inputs* to see what was kept out, and why.
3. **Market Shock Lab** — three one-click presets:
   - For an accepted item, copy the full passage and URL of a verified news item.
     A preset is quarantined if the current feed cannot substantiate it.
   - *Fake event* (uncorroborated fraud claim from an unknown domain) → quarantined; the
     trusted forecast does not move.
   - *Poisoned document* (prompt injection) → quarantined as **malicious** with the exact
     patterns listed; it never reaches analyst context.
   Each injection preserves the previous run and shows a before/after diff.
4. **Paper Portfolio** — select runs, build, inspect constraints, run extra stress shocks.

---

## Data sources and terms

| Source | Used for | Notes |
| --- | --- | --- |
| [yfinance](https://github.com/ranaroussi/yfinance) (Yahoo Finance) | End-of-day adjusted price history for `*.NS` tickers and `^NSEI` | **Delayed, not real-time.** The UI and API both state this. Subject to Yahoo's terms; used here for non-commercial educational research. |
| Google News RSS (India edition) | Recent attributed headlines and RSS summaries | Headline and summary only; full article bodies are not fetched. The originating publisher is read from the RSS `<source>` element, since Google News is a syndicator. |
| Official exchange/company filing URLs | Explicit filing ingestion | PDF/HTML passages are extracted only from allowlisted exchange or configured company domains. URL discovery is not automatic. Publication time may be unavailable. |
| Judge-submitted feed items | Market Shock Lab | Arbitrary text with an optional URL. Treated as untrusted data; the declared `event_type` is recorded as a hint and never used for routing or verification. |

Every claim in the UI links to the document and passage it came from. Nothing is cited
that was not actually retrieved.

Company filings are fetched only for configured company URLs or explicit `filing_urls`
on a research request. The adapter verifies allowed hosts and extracts inspectable
PDF/HTML passages. Automatic exchange announcement discovery remains unimplemented.

---

## Models and AI assistant disclosure

- **Analyst and judge agents:** provider-agnostic adapter supporting Anthropic,
  OpenAI and Gemini over plain HTTP,
  selected by `LLM_PROVIDER` plus the matching API key.
- **Forecasting:** scikit-learn `LogisticRegression` and a transparent empirical base
  rate. No LLM is involved in any number.
- **Portfolio:** deterministic Python. No LLM is involved in any weight or risk figure.
- **AI coding assistants:** Claude Code and OpenAI Codex were used to develop and review
  this repository. Offline tests were executed locally; live model behavior has not been
  validated in this integration pass.

### Fixture mode

With no LLM credential configured, the analyst and judge roles are served by
**deterministic fixtures** in `backend/app/services/agents/fixtures.py`. These are not
language models and are never presented as such:

- every report carries `mode: "fixture"`,
- the UI labels them `FIXTURE (NOT MODEL OUTPUT)` and the health banner says so,
- a run warning states it explicitly,
- they read the same verified evidence, cite real evidence IDs, and format every number
  from the market observation rather than inventing one.

Set `ANTHROPIC_API_KEY` in `backend/.env` to switch the same pipeline to live model calls.
Gemini is also available: set `LLM_PROVIDER=gemini` and `GEMINI_API_KEY` in
`backend/.env`, or enter a Gemini key in the frontend for the current tab. A key entered
in the frontend is sent only with new research and Market Shock rerun requests. It is
held in React memory, cleared on reload, and excluded from saved runs and API
responses. Use HTTPS when hosting the frontend and API remotely. The run's report
`mode` and `model_name` show whether model output or labelled fixtures were used.
Everything else — verification, citation validation, forecasting, portfolio, shock
handling — is live in both modes.

---

## Architecture

Modular monolith. Domain logic is independent of HTTP routes and provider SDKs.

```
backend/app/
  main.py              FastAPI app, CORS, uniform error handling
  config.py            Settings, company universe, trusted publisher list
  schemas/             Pydantic contracts (mirrored in frontend/src/types/contracts.ts)
  api/                 Routes: meta, research, portfolio
  services/
    ingestion/         yfinance adapter, Google News RSS adapter, guarded URL fetch
    evidence/          injection detection, verification/quarantine, claim validation
    agents/            LLM adapter, prompts, fixtures, debate orchestration
    forecasting/       features, forecast engine, scenario overlay
    portfolio/         allocation, constraints, stress
    research/          pipeline orchestration, run diffing, provenance and decision intelligence
  repositories/        persistence protocol + in-memory implementation
frontend/src/
  types/contracts.ts   TypeScript mirror of the Pydantic contracts
  services/api.ts      typed API client with structured errors
  components/          shared UI, evidence and citation drill-down
  pages/               the four views
```

### API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | What is live: data providers, agent mode, storage durability |
| GET | `/api/companies` | Configured company universe |
| POST | `/api/research/runs` | Start a research run (`{ticker, gemini_api_key?}`) |
| GET | `/api/research/runs` | Recent runs |
| GET | `/api/research/runs/{id}` | One run |
| GET | `/api/research/runs/{id}/graph` | Claim-to-passage dependency graph |
| GET | `/api/research/runs/{id}/impact/{evidence_id}` | Conservative impact trace; optional `portfolio_id` query |
| GET | `/api/research/runs/{id}/audit` | Chronological decision history across run versions |
| POST | `/api/research/runs/{id}/shock` | Inject a feed item and re-run (`{text, source_url?, event_type?, portfolio_id?, gemini_api_key?}`) |
| POST | `/api/portfolio` | Build a paper portfolio (`{run_ids, virtual_capital?, constraints?}`) |
| POST | `/api/portfolio/stress` | Re-stress a portfolio |
| POST | `/api/portfolio/{id}/monitor` | Record a later provider-dated close and update paper NAV drawdown |
| GET | `/api/portfolio/{id}` | One portfolio |

Creation and shock requests wait for the terminal snapshot and return HTTP 200. Inspect
`status` (`complete`, `partial`, or `failed`), `stages`, and `warnings` even on success.
While a request is active, list runs to discover its ID and GET that ID for saved progress.
The list defaults to the latest 25 runs and accepts `limit` from 1 to 100.

A shock response contains `item`, `previous_run`, the new `run`, and `diff`. Each child
rechecks all submissions against fresh evidence. Currently the full trimmed passage must
match verified provider text and any supplied URL must match its source. Quarantined items
are linked to the submission through `origin_id`. The diff compares evidence hashes,
baseline probability and annualised volatility over 20 sessions. A missing value means
the corresponding comparison is unavailable. Portfolio stress is a separate operation.

Each completed run also includes `dependency_graph`, rule-based `confidence`,
`execution_metrics` and `audit_events`. Graph edges show explicit claim citations and
possible downstream use; they do not prove causation. Evidence impact identifies claims,
statistical forecasts, scenario overlays and linked paper portfolios that may require
reassessment after invalidation. Confidence is a qualitative sufficiency assessment,
not a calibrated probability. If verified documents or the benchmark forecast are
insufficient, the Judge outlook abstains while the statistical forecast remains visible.

Shock responses include `counterfactual`: an accepted event shows the actual verified
path and a clearly labelled previous-snapshot rejection path. For a quarantined event,
the hypothetical acceptance path is unavailable because inventing an outcome would
fabricate evidence. A rejected event reuses validated analyst and Judge conclusions only
when current trusted provider evidence, market observation and model mode match. Cited
evidence IDs are rebound to the new run; verified events always recompute the debate.
`execution_metrics` records the cache decision, model request count, estimated token
count and elapsed time. Token estimates use characters and are not provider billing.

Supply `portfolio_id` from a portfolio built with the parent run to receive
`portfolio_reassessment`. It contains complete `previous` and `current` portfolio
snapshots, including holdings, sector exposure, risk metrics, violations and the same
stress assumptions. A verified event proposes a new constrained paper allocation using
the statistical forecast from the fresh run. The labelled hypothetical scenario estimate
does not determine weights. A quarantined event returns the identical existing portfolio
as both snapshots and creates no new allocation. The previous portfolio remains stored.

`POST /api/portfolio/{id}/monitor` fetches a complete, later adjusted close for every
holding. It adds a provider-dated paper NAV mark and updates `observed_drawdown`; same-day
or missing closes are rejected. This is observed **paper** performance after creation,
not a broker track record. `simulated_drawdown` is a hindsight back-simulation of current
weights, while stress results are hypothetical asset shocks. A paper drawdown beyond the
configured threshold blocks new risk in a subsequent verified-event reassessment, leaving
the proposed portfolio in cash. No orders are executed. The UI calls the monitor
endpoint and passes `portfolio_id` with its shock request to display these results.

The forecast diagnostics now include historical stock versus NIFTY 50 returns, training
and validation rates, mean holdout probability, calibration gap and Brier comparisons.
The horizon-sized purge remains in
place. Overlapping labels and single-holdout model selection limit calibration claims;
`backtested` is not a claim of statistical calibration.

Unknown tickers return 400, missing resources 404, unfinished shock parents 409,
oversized submissions 413, and invalid request fields 422. Interactive request and
response schemas are available at `/docs`.

Errors are uniform: `{"error": {"code", "message", "detail"}, "at": "…"}`.

### Frontend integration assumptions

These are the things the UI takes for granted about the backend. If a change breaks one,
the UI breaks with it, so they are worth keeping in view.

**Contracts**

- `frontend/src/types/contracts.ts` is a hand-maintained mirror of the Pydantic schemas.
  There is no codegen, so a field added in `backend/app/schemas/` must be added here too.
  TypeScript will not catch a drift where the backend *stops* sending a field.
- Every list the UI maps over (`evidence`, `quarantined_items`, `agent_reports`,
  `rebuttals`, `warnings`, `holdings`, `stress_results`, `violations`, `notes`) is assumed
  present and never `null`. The backend returns `[]` for empty.
- Nullable by contract, and handled as such in the UI: `forecast.probability`,
  `forecast.diagnostics`, `risk_metrics.observed_drawdown`, `evidence.published_at`,
  `company_name`, `source_url`. Everything else is assumed non-null.

**Request and response shape**

- `POST /api/research/runs` is **synchronous**: the UI holds one request open for the whole
  pipeline. While it is pending, the frontend polls `listRuns` and `getRun` for checkpointed
  stage progress; when no checkpoint is visible it shows a provisional timed animation.
  The 202-plus-polling job contract in `AGENTS.md` is not implemented.
- Only one run is held per ticker in UI state. Re-running the same ticker replaces it.
- The shock endpoint returns the full new run plus `item`, the feed item just submitted.
  The UI filters quarantine on `origin === "feeditem::<item.id>"` to show how *this*
  submission was handled, because reruns carry earlier injected items forward.
- Portfolio construction is a fresh `POST /api/portfolio` each time; nothing is cached
  client-side, and `min_probability` is sent as a fraction (the input collects a percent).

**Environment**

- Base URL comes from `VITE_API_BASE_URL`, defaulting to `http://127.0.0.1:8000`.
  `frontend/.env.local` overrides it (this checkout uses `:8010`).
- The backend allows any `localhost`/`127.0.0.1` port by CORS regex, because Vite moves
  port when one is busy. Credentials are not sent, so this exposes local reads only.
- No authentication, no tokens, no cookies. Adding auth would change every call site.

**Honesty rules the UI enforces**

- `GET /api/health` is fetched once at boot and its `agents.mode` drives the banner.
  If the backend is in fixture mode the UI says so in the header, on every run card, and
  on any evidence item whose `provenance.mode` is `fixture`. Fixture output is never
  rendered without that label.
- The UI never computes a probability, weight or risk number itself. Every figure shown
  is rendered straight from the response; formatting is the only client-side arithmetic.

---

## Key design decisions

**Trusted domains do not establish truth.** The publisher allow-list makes a source
*citable*, not correct. Claim support is checked separately, and an injection attempt
published on a trusted domain is still quarantined (there is a test for exactly that).

**Syndicated copies are not corroboration.** Five outlets republishing one wire story
share a headline fingerprint and corroborate nothing. A material allegation — fraud, a
regulatory probe, insolvency — is accepted only with two *distinct* stories from two
distinct trusted publishers. Lack of corroboration is recorded as "not corroborated",
never as proof of falsity.

**Injection defence is structural, not just regex.** Patterns are defence-in-depth. The
load-bearing controls are: quarantined content never enters a prompt at all; evidence is
delivered inside delimited `<UNTRUSTED_DOCUMENT>` blocks after delimiter-breaking
sanitisation; agents have no tools, no shell and no network; and every returned claim is
re-validated against a fixed evidence set, so a model that is successfully manipulated
still cannot publish an uncited or mis-cited claim.

**Not every shock should move the number.** The statistical probability is computed from
price history against the benchmark. A verified policy-rate change moves the discount rate
for *every* listed company, so its effect on one stock *relative to the index* is not
determined by the event; the baseline is left alone and the reasoning is published. A
verified company-specific event with clear direction (earnings, a regulatory decision,
or a contract outcome) can shift a
**separately labelled, explicitly hypothetical scenario estimate** by a declared
assumption, never the statistical baseline. Scenario rules live in
`services/forecasting/scenario.py`.

**An unvalidated probability is never called calibrated.** The logistic model is used only
if it beats the base rate on a chronological holdout with a 20-session purge between train
and validation. On the live data we tested, it did not, so the system reports the empirical
base rate and marks it `unvalidated`. That is the honest answer, not a bug.

**Risk limits are not breached by rounding.** Weights are floored, not rounded, so a
presentation rounding cannot push a sector above its cap.

---

## Tests

```bash
cd backend
.venv/bin/python -m pytest -m "not live"   # deterministic; no network or paid model calls
.venv/bin/python -m pytest -m live         # 6 external-provider tests; requires network
cd ../frontend && npm run build            # type-check + production build
```

See `FINAL_AUDIT.md` for the latest exact offline test and build results. Live provider
tests and paid LLM tests require separate credentials/network access and are not part of
the deterministic suite.

Coverage maps to the acceptance criteria:

| Requirement | Tests |
| --- | --- |
| Real market fetch returns timestamped observations or an explicit provider error | `test_live_providers.py`, `test_pipeline.py::test_market_data_outage_fails_honestly…` |
| Three analysts, rebuttals, separate judge; no unsupported claim shown as verified | `test_pipeline.py::TestBaselineRun` |
| Fabricated evidence IDs and mismatched passages rejected | `test_validation.py` |
| Unverified allegation and injected instructions quarantined; forecast unchanged | `test_verification.py`, `test_pipeline.py::TestMarketShock` |
| Verified event triggers reassessment with an audit trail | `test_pipeline.py::test_real_verified_event_is_accepted_and_audited` |
| Portfolio obeys position, sector, cash and long-only limits; infeasible cases handled | `test_portfolio.py::TestAllocation`, `TestPortfolioConstruction` |
| Stress loss and drawdown tested independently | `test_portfolio.py::TestStressAndDrawdown` |
| Forecast validation prevents look-ahead leakage | `test_forecasting.py::TestLabelConstruction` |
| Frontend builds and the core flow works end to end | `npm run build`, plus a manual browser pass of all four views |

---

## Limitations

These are real and we would rather state them than paper over them.

- **Filings are discovered from official company investor pages.** The backend follows
  a bounded set of links to PDF filings for the five supported companies. Explicit
  filing URLs remain supported. Site changes, blocked requests, missing PDFs or
  scanned image PDFs yield a visible failed filing stage and no invented citation.
- **Prices are end-of-day and delayed.** Nothing here is a real-time quote.
- **News is headline plus RSS summary.** Full article bodies are not retrieved, so a claim
  is only ever supported to headline depth.
- **The probability is a base rate.** On the data we tested, the logistic model did not
  beat it out of sample, so the reported number does not discriminate between market
  states and is marked `unvalidated`. Overlapping 20-session windows also make the
  effective sample smaller than the row count suggests.
- **Scenario magnitudes are declared assumptions**, not fitted effect sizes. They are
  labelled as such in the API and the UI.
- Set `MONGODB_URI` and optionally `MONGODB_DATABASE` for MongoDB Atlas. In development,
  no URI or a connection failure uses process-local storage. In production, a configured
  but unavailable MongoDB fails the health check. Check
  `/api/health` for the active backend and durability before starting a run.
- **Injection detection is pattern-based** and will not catch every phrasing. The
  structural controls described above are what the system actually relies on.
- **Fixture analysts** are in use unless an LLM key is configured.
- **Single-company portfolios in the demo.** The API accepts multiple `run_ids` and the
  allocator handles multi-name and multi-sector books (tested), but the walkthrough
  analyses one company at a time.
- **No authentication.** Put the API behind a trusted gateway before public exposure.
  In-process rate and LLM quotas are per worker and reset on restart; one worker is
  configured in the supplied container. An external gateway is needed for shared
  multi-instance quotas and trusted client IP handling.

## Remaining work

1. Validate filing discovery and retrieval against current official sites in the deployment region.
2. Strengthen the forecast: cross-sectional features and a walk-forward evaluation, so a
   conditional model can earn a `backtested` calibration status honestly.

## Backend deployment

Build `backend/Dockerfile` from the `backend` directory. It runs one Uvicorn worker
as a non-root user and checks `GET /api/health`. For example:

```bash
docker build -t investiai-api ./backend
docker run --rm -p 8000:8000 --env-file backend/.env investiai-api
```

Set `APP_ENVIRONMENT=production`, `MONGODB_URI`, `MONGODB_DATABASE` and
`CORS_ORIGINS` (a JSON array of exact HTTPS frontend origins). Supply any hosted LLM
key as a server environment variable; the optional Gemini request key remains in a
`SecretStr` request field and is excluded from responses and stored runs. Use HTTPS
between browser and API, redact request bodies at the reverse proxy, and do not put
keys in URLs, access logs or frontend build variables. Set the API rate, concurrent
research and LLM budgets from `.env.example` to match provider quotas. The default
localhost CORS regex is disabled when `APP_ENVIRONMENT=production`.

`GET /api/health` reports model fixture/live mode and storage durability. The
container health check must fail if a configured production MongoDB is unreachable.
Deploy behind a gateway with request body limits and a shared rate limit if running
multiple replicas. The built-in URL fetcher checks public DNS answers, restricts
ports and redirects, and caps downloaded bytes; an egress firewall or proxy is still
recommended to close DNS rebinding and network policy gaps. Do not claim the backend
is live-provider validated until external source and LLM smoke tests run.
