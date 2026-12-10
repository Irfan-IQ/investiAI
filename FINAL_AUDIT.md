# InvestiAI final technical audit

**Review date:** 10 December 2026 (IST). **Scope:** repository state after integration; educational research and paper trading only.

Reviewed `AGENTS.md`, `README.md`, the local `PromptWaves_Build_Plan.pdf`, recent Git changes, backend services and schemas, and automated tests. The PDF is an earlier build plan with a different proposed stack; `AGENTS.md` is the current implementation contract. No separate organizer-hosted problem statement is present in this checkout.

## 1. Eight mandatory requirements

| Requirement | Status and evidence |
| --- | --- |
| Current Indian company research from prices, news, filings and sentiment | **Implemented in code; live validation pending.** Timestamped adjusted NSE/NIFTY history and attributed news are wired. Deterministic sentiment uses verified documents. HTML/PDF filings are discovered from official investor pages for the five supported companies or fetched from explicit URLs. Missing or inaccessible documents produce no citation. Live providers were not retested in this pass. |
| Three independent analysts, rebuttal and separate Judge | **Implemented in code.** Bull, Bear and Quant run independently, then one rebuttal round and a Judge. Fixture mode is labelled. Hosted-model behavior still requires a credentialed test. |
| Directional probability with benchmark and horizon | **Implemented.** The forecast states direction, probability, NIFTY 50 benchmark, 20-session horizon, method, holdout diagnostics and limitations. Insufficient data returns unavailable. The historical base rate is not called calibrated. |
| Every factual claim traceable to real supporting evidence | **Implemented with limits.** Supported claims retain source IDs and passages; unknown IDs, unsupported numeric statements and mismatched passages are rejected. The new graph exposes claim-to-passage links. Lexical support checks are not a semantic proof of truth. |
| Reject rumours, hype, unverified news and prompt injection | **Implemented with limits.** Unverified and malicious items are quarantined before agent context; duplicate/syndicated stories do not count as independent corroboration. Adversarial tests pass. Detection cannot guarantee all attacks are found. |
| Risk-managed paper portfolio and stress tests | **Implemented.** Deterministic position, sector, cash and long-only limits, delayed-close paper NAV monitoring, drawdown intervention and hypothetical stress results are exposed. No broker or real order path exists. |
| Beginner explanation | **Implemented.** The Judge thesis contains a beginner explanation; fixture and model output are labelled. Confidence can abstain from a directional thesis when evidence is inadequate. |
| Disclosure and arbitrary live shock reanalysis | **Implemented in code.** Every run/portfolio carries educational risk language. Arbitrary text can be submitted and independently verified; accepted shocks rerun research and optionally reassess a linked portfolio. Actual live-provider/LLM behavior has not been validated in this pass. |

## 2. Integration completed

- Preserved Pydantic/TypeScript contracts and existing FastAPI dependency injection. Research reruns retain explicit filing URLs.
- Added explicit forecast direction and kept statistical forecasts separate from hypothetical scenario estimates.
- Connected verified shock outcomes to constrained portfolio reassessment; quarantined items preserve the previous allocation.
- Maintained separate observed **paper** NAV marks, hindsight simulated drawdown and hypothetical stress loss.
- Kept old research and portfolio snapshots with `previous_run_id` and `previous_portfolio_id` links. MongoDB and in-memory repositories serialize the expanded run contract without a new database service.

## 3. Backend innovations

1. **Provenance/dependency graph:** each published claim maps to verified source passages, locator, content hash, agent and possible downstream thesis. Forecast and scenario source IDs are explicit. The impact endpoint traces a candidate evidence invalidation to claims, forecast, scenario and linked paper portfolio. This is conservative lineage, not proven causality or an automatic invalidation operation.
2. **Counterfactual shock response:** accepted events show the actual verified path and a labelled previous-snapshot rejection path; rejected events have no fabricated accepted path. Affected evidence and changed paper position tickers are listed. Snapshot and market-timing limitations are explicit.
3. **Adaptive research sufficiency:** a qualitative assessment uses verified document count, independent publishers, age, opposing analyst outlooks, opposing sentiment signals and forecast validation status. It can abstain from a directional thesis. It is not a calibrated confidence probability.
4. **Selective debate reuse:** fresh market/news/filing verification always runs. A rejected shock can reuse validated analyst and Judge conclusions only when trusted content, market observation and model mode match. Citations are rebound to current verified evidence IDs. Verified shocks, provider failures or changed observations force recomputation. Per-run cache decision, latency, model request count and character-based token estimate are recorded.
5. **Decision history:** each persisted run records verification, quarantine, debate, forecast, shock and portfolio decisions. The audit endpoint walks the version chain chronologically.

## 4. API and schema changes

| Endpoint | Added output |
| --- | --- |
| `GET /api/research/runs/{id}` | `dependency_graph`, `confidence`, `execution_metrics`, `audit_events`, `debate_fingerprint`, retained `filing_urls`; `forecast.direction` |
| `GET /api/research/runs/{id}/graph` | Structured claim-to-passage graph |
| `GET /api/research/runs/{id}/impact/{evidence_id}?portfolio_id=...` | Evidence invalidation impact trace |
| `GET /api/research/runs/{id}/audit` | Chronological run-version decision events |
| `POST /api/research/runs/{id}/shock` | `counterfactual` alongside the existing run diff and optional `portfolio_reassessment` |

The frontend TypeScript contracts and API client mirror these fields. Existing views show direction, research sufficiency, cache/model usage and the shock counterfactual without CSS or visual redesign. Older stored snapshots load with defaults for new optional fields; a fresh run is needed to populate lineage and metrics.

## 5. Automated tests

Command: `cd backend && ..\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -m "not live" -q --tb=short`.

The prior integration run passed **193 offline tests**, deselected **6 live-provider tests**, and reported one Starlette deprecation warning. The release run below supersedes that count. `npm.cmd run build` passed in the prior integration pass; no UI code was changed in this release pass. No paid model endpoint was called.

## 6. Remaining bugs and limitations

- Official company filing discovery is automatic for the five supported tickers and bounded to two documents, with a one-hop investor-page traversal. Website redesigns, PDF names without filing terms, blocked access, scanned PDFs, and provider outages can yield no filing. RSS news is headline/summary depth, and adjusted prices are delayed.
- Evidence verification and sentiment are deterministic heuristics. The dependency graph cannot prove semantic causality; the impact endpoint is read-only and does not mutate historical source truth.
- One chronological holdout and overlapping outcome windows limit calibration claims. Scenario shifts are declared hypothetical assumptions and never feed portfolio weights.
- Selective reuse only avoids the debate; fresh provider fetch, verification and statistical forecast computation still occur. Cache hits are never guaranteed when provider content or market observations change.
- Per-run token counts are estimates from characters, not provider billing. Request counts count application model calls, not provider retries.
- In-memory persistence is non-durable. MongoDB Atlas durability requires a valid `MONGODB_URI` and connectivity; configured production MongoDB failure makes the health check fail. Remote deployment needs HTTPS, reliable provider access and careful handling of user-entered Gemini keys; the app has no authentication.
- API, concurrent research and model budgets are in-process. A one-worker container is supplied; multi-instance deployments need a shared gateway quota. Client identity is the transport peer, not untrusted forwarded headers. DNS is checked before external fetching but an egress firewall is needed to close DNS rebinding gaps.

## 7. Tests requiring live LLM API access

With a real hosted credential, validate structured JSON across three analyst calls, three rebuttals and the Judge; provider timeout/error fallback; citation rejection on actual model prose; live-key shock rerun; and key redaction in logs and responses. These were **not run** to avoid paid API usage. The six separate live-provider tests need network access to yfinance and Google News but no LLM credential.

## 8. Estimated LLM requests for a complete demo

With a hosted model, one fresh research run makes **7 application model calls** (3 analysts, 3 rebuttals, 1 Judge). One verified shock adds **7**. Rejected malicious/fabricated shocks with unchanged trusted inputs add **0** debate calls each through selective reuse. Thus a baseline, verified shock and two rejected shocks would make about **14 application calls**. Provider retries may increase HTTP attempts; changed data or failed cache conditions can add another 7 per rerun. Fixture mode makes **0 paid LLM calls**.

## 9. Deployment readiness

The offline backend gate passes and a backend container recipe, health check, CORS environment switch and deployment instructions are prepared. A deployed URL, demo video, screenshots, live filing/market/news checks, live LLM checks, container build, and configured durable storage are **not verified in this audit**. Deployment/push was not performed.

## 11. Backend release freeze (10 December 2026)

- Added official filing index discovery for TCS, Infosys, Reliance, HDFC Bank and Sun Pharma. It follows at most two official investor-page hops and retrieves at most two qualifying PDFs; explicit request URLs still take precedence. Discovery URLs are starting points only; only fetched, extracted document text can become evidence.
- Added configurable per-client API rate limiting, per-process concurrent research admission and duplicate in-flight rejection, plus per-run and hourly model-call budgets. Budget exhaustion uses labelled fixture fallback through the existing debate path. Model HTTP retry count remains at most two attempts per application call.
- Converted all server LLM keys to `SecretStr`, retained request-scoped Gemini keys without persistence, disabled localhost CORS in production, required MongoDB for production health, and tightened URL length, port, credential and redirect handling. Standard API error envelopes are preserved.
- Verified that run responses expose `dependency_graph`, `confidence`, `execution_metrics` and `audit_events`; graph, impact and audit routes are covered by offline tests. Shock responses expose `counterfactual` and optional `portfolio_reassessment` with both portfolio snapshots, holdings, sector exposure, cash, constraints, risk metrics and stress results.
- Final command: `cd backend && ..\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -m "not live" -q --tb=short`. **201 passed, 6 live-provider tests deselected, 1 Starlette deprecation warning.** `npm.cmd run build` passed. `git diff --check` passed with only line-ending notices. No paid LLM call was made.

**Release limitations:** Filing discovery has offline mock coverage, not a confirmed live retrieval for every company. Production needs current source-site checks, Atlas connectivity, TLS, a gateway for public use, and a live model smoke test with a credential. The Docker image was not built because Docker is not installed in this environment. No frontend styling or architecture was changed.

## 10. Judge demonstration sequence

1. Start backend and frontend; show `/api/health` storage, provider and fixture/live mode.
2. Research `TCS.NS`; inspect the delayed market timestamp, three analyst roles, Judge explanation, explicit forecast direction and diagnostics.
3. Open a supported claim and its exact source passage; use `/graph` and `/impact/{evidence_id}` to show downstream lineage.
4. Build a paper portfolio; show position/sector/cash limits and hypothetical stress losses. On a later session, run `/api/portfolio/{id}/monitor` to show observed paper drawdown separately.
5. Submit a genuine passage copied from a freshly verified source with `portfolio_id`; show accepted evidence, actual-vs-rejection path, fresh debate, scenario label and before/after portfolio.
6. Submit an unsourced fraud allegation and a prompt injection; show quarantine, unchanged trusted portfolio, cache hit and zero additional model calls when trusted inputs remain identical.
7. Show `/api/research/runs/{id}/audit` across versions, then repeat the risk disclosure and fixture/live distinction.
