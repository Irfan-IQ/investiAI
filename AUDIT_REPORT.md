# PromptWaves implementation audit

Audited on 9 December 2026 against `AGENTS.md`, `INITIAL_PROMPT.md`, `README.md`, the five-page `PromptWaves_Build_Plan.pdf`, the tracked application source, schemas, tests, and executed local checks. The PDF is an earlier proposed build plan with a different stack and design defaults; `AGENTS.md` explicitly selects the current modular monolith, React/Vite, FastAPI and portfolio defaults. This is an internal engineering assessment. No application code was changed during this audit. Percentages and judging marks are estimates, not organiser scores.

## 1. Executive summary

The repository builds and its core research, debate, forecast, paper portfolio, and shock API path works in tests. Live yfinance and Google News provider tests passed when network and yfinance cache access were available. The configured environment has **no Anthropic or OpenAI key**, so actual research currently uses labelled deterministic analyst and Judge fixtures. MongoDB is not configured, so runs are process-local.

The largest correctness risk is in `VerificationService._corroborating_domains`. A controlled check showed that a Reuters fraud allegation was marked verified when the only second trusted item was an unrelated Mint weather article. The Market Shock endpoint also accepts a submitted item as verified only when its whole passage matches a newly retrieved news passage. It does not fetch and authenticate the submitted URL itself. Filings and sentiment adapters are not connected to normal research. The portfolio is created separately from a research run and is not recomputed by shock reanalysis. These gaps prevent a claim of hackathon readiness.

## 2. Overall estimated completion

**64% implemented; 55/100 estimated judging readiness.** The percentage reflects a functional vertical slice with several mandatory functions incomplete or insufficiently verified. A passing fixture test does not prove live LLM behaviour, source authenticity, deployed operation, or submission assets.

## 3. Eight mandatory requirements

| Requirement | Status / estimate | Working evidence and tests | Missing, integration issue, remaining effort |
| --- | --- | --- | --- |
| Autonomous research | **PARTIAL, 65%** | `MarketDataService.fetch_history`, `build_observation` in `backend/app/services/ingestion/market_data.py` fetch adjusted NSE stock and `^NSEI` history through yfinance. `NewsService.fetch` reads Google News India RSS headlines and summaries. UTC retrieval and publication fields exist in `schemas/evidence.py`. Six live-provider tests passed, including a live end-to-end research test. Quotes are delayed historical data. | `FilingService.fetch` and `EvidenceCollector.collect` exist but `ResearchPipeline._execute` never calls them. PDF extraction is unavailable. There is no sentiment adapter or filing-derived financial statement metrics. RSS summary is not a full source passage. **0.5–1.5 days** to connect a usable official filing path and honest failure handling; sentiment is additional work. |
| Multi-agent debate | **PARTIAL, 70%** | `DebateService.run` in `backend/app/services/agents/debate.py` launches Bull, Bear, Quant concurrently, then one Bull↔Bear and Quant→Bull rebuttal round, then `_judge`. `tests/test_agents.py` and `tests/test_pipeline.py` pass with stubs and fixtures. | All roles use one configured LLM with different prompts. They exchange bounded report text through orchestration rather than autonomous peer messages. No live paid-model call was made because credentials are absent. Free-text argument and Judge prose can contain unvalidated facts. **0.5–1 day** to test a real model and close prose validation. |
| Probabilistic forecasting | **PARTIAL, 72%** | `features.build_dataset` creates lagged relative returns and volatility, with a forward 20-session outperformance label. `ForecastService.forecast/_validate` in `backend/app/services/forecasting/engine.py` use empirical frequency or logistic regression if it beats a train-only baseline on a chronological holdout with a 20-row purge. Diagnostics and Brier scores are tested in `tests/test_forecasting.py`. Direction, NIFTY 50 benchmark and 20-session horizon are in `Forecast.event`. | The base rate is labelled unvalidated and overlapping windows lower effective sample size. `BACKTESTED` is a held-out result, not proven probability calibration. The baseline does not respond to news; a verified item may cause a separately labelled rule-based scenario estimate. No rolling or cross-company external validation. **0.5–1 day** for a defensible evaluation and calibration study. |
| Citation accuracy | **PARTIAL, 50%** | `Evidence` stores ID, URL, title, passage, locator, hash and timestamps. `ClaimValidator.validate` checks IDs, numbers and term overlap; `DebateService.run` omits rejected structured claims. `EvidenceDetail` in `frontend/src/components/evidence.tsx` exposes drill-down. Tests for fabricated IDs and mismatched numbers pass. | Term overlap cannot establish entailment or detect all semantic reversals. The title is also included in support text. Free-text arguments, rebuttals, summary, explanation and outlook are not checked as claims. RSS wrapper URLs may not open the publisher's exact article. `Locator` is generally `headline_and_summary`, not a document page or paragraph. **1–2 days** for source-passage attribution and stronger claim-level support checks. |
| Manipulation resistance | **PARTIAL, 40%** | `injection.detect_injection/detect_hype`, `verification.verify_documents`, `ClaimValidator`, and quarantine prevent known prompt patterns, hype and unsupported feed items from entering the structured evidence set. Adversarial tests pass. | **Critical reproduced flaw:** unrelated trusted stories corroborate a material allegation. Domain/source-element trust is not source-authentication or semantic corroboration. Duplicate detection uses normalized headline fingerprints and does not prove coordinated campaigns. Pattern checks are bypassable, and whole-document quarantine discards benign content mixed with instructions. A forged or malformed source could still affect what is classed as verified. **0.5–1 day** for a safe minimum fix and regression tests; further adversarial evaluation is P1. |
| Risk-managed paper portfolio | **PARTIAL, 72%** | `allocation.allocate`, `PortfolioService.build`, `stress.apply_stress`, `max_drawdown` enforce long-only position, sector and cash limits, hold residual cash, and label simulated drawdown versus hypothetical stress. `tests/test_portfolio.py` passes. | The API never supplies `observed_nav`, so observed drawdown stays null and actual drawdown intervention cannot operate through normal use. Simulated drawdown is flagged but can leave allocations in place. Research shock does not rebuild a portfolio or rerun its stress results. No simulated transaction ledger/history. **0.5–1 day** to connect portfolio history and shock recomputation. |
| Beginner explainability | **PARTIAL, 78%** | Four frontend views, plain-language `Thesis.beginner_explanation`, uncertainty, evidence detail, forecast diagnostics, portfolio notes, loading/error/empty states. TypeScript/Vite production build passed. | A first-time investor may mistake the `Real event` shock preset for authenticated news; it is only accepted when the same passage appears in a fresh provider feed. Current UI states an item was verified if it is absent from the submitted-item quarantine, without checking an accepted item by origin. No Indian-language or voice mode. Browser accessibility and user usability were not manually tested. **0.5–1 day** for clarity and user testing. |
| Financial guardrails | **PARTIAL, 82%** | `ResearchRun.disclosure`, `/api/health`, `Disclosure` in `frontend/src/components/common.tsx`, delayed-data labels and paper-only portfolio. No brokerage integration or real-trade endpoint was found. Tests cover disclosure. | Hosted model prose can still produce an unvalidated recommendation or guarantee, since only structured claims are filtered. No real-model red-team test was run. **0.5 day** for output checks and a demo review. |

## 4. Actual LLM and AI architecture

`backend/app/config.py` defaults to `LLM_PROVIDER=anthropic`, `ANTHROPIC_MODEL=claude-sonnet-5-5`, `OPENAI_MODEL=gpt-4o-mini`, 60-second per-call timeout and 2,000 output tokens (adapter cap 4,096). Runtime configuration check found `ANTHROPIC_API_KEY=False`, `OPENAI_API_KEY=False`, `MONGODB_URI=False`. These are presence checks only; no values were printed. The default model identifiers are documented by [Anthropic](https://platform.claude.com/docs/en/models/overview) and [OpenAI](https://developers.openai.com/api/docs/models/gpt-4o-mini). Their availability to this account was not tested.

| Component | Provider and actual execution | Output and bounds |
| --- | --- | --- |
| Bull, Bear, Quant | Same selected Anthropic or OpenAI HTTP adapter, each with a distinct system prompt; currently deterministic fixture reports in `agents/fixtures.py`. | Concurrent calls. JSON object parsed into `AgentReport`. Verified evidence rendered in bounded untrusted blocks. Unsupported structured claims removed. |
| Rebuttals | Same selected adapter; currently three fixture rebuttals. | One bounded round. JSON `points` and `concessions`. |
| Judge and beginner explanation | Same selected adapter; currently fixture thesis and explanation. | One call after rebuttals. JSON parsed into `Thesis`; supporting claims validated. Free prose is not separately checked. |
| Research agent | `ResearchPipeline` orchestrates services; it is not a separate LLM. | No direct model call beyond debate. |
| Evidence verification and injection detection | Deterministic Python rules and claim validator, no LLM. | `verification.py`, `injection.py`, `validation.py`. |
| Market Shock analysis | Full pipeline rerun plus deterministic scenario rules, no additional dedicated LLM. | Can repeat the normal seven model calls if configured. |
| Forecast and portfolio | pandas/NumPy/scikit-learn and deterministic Python, no LLM. | Numeric results do not come from model text. |

With a configured key, a successful run makes **seven logical LLM calls**: three analysts in parallel, three rebuttals in parallel, one Judge. Each HTTP request can retry once for transport errors, timeout, 429 or selected 5xx statuses, so up to 14 HTTP attempts. `httpx` is used directly; no provider SDK. Calls have a configured timeout, input-character cap, response-character cap, evidence-count cap and output-token cap. No temperature is set. OpenAI requests `json_object`; Anthropic is prompted for JSON and parsed client-side. Pydantic report objects are constructed after parsing; this is not strict provider-side schema enforcement. A failed call substitutes a labelled fixture for that role. There is no alternate paid provider fallback. Cost and latency cannot be measured without a real call, token usage accounting or observed response times. For scale only, seven calls at an **assumed** 2,000 input and 500 output tokens each would use 14,000 input and 3,500 output tokens; actual use may differ substantially. [Anthropic pricing](https://platform.claude.com/docs/en/models/sonnet-5-5/overview).

No hardcoded credential was found in tracked application files inspected; only `.env.example` is tracked among environment files. This is not a substitute for a dedicated secret scan. The README's AI assistant disclosure names Claude Code only and should be reconciled with actual development history before submission.

## 5. Actual execution flow

`frontend/src/App.tsx` calls `services/api.ts` → `POST /api/research/runs` in `api/research.py` → `ResearchPipeline.run` → yfinance stock and benchmark histories → computed market observation → Google News RSS → `VerificationService` → `DebateService` → `ForecastService` → in-memory repository → frontend dashboard and debate views. `POST /api/portfolio` is a **separate later action**: it reads saved runs, fetches prices again for simulation and calls `PortfolioService.build`. `POST /api/research/runs/{id}/shock` creates a child run and returns a diff. The frontend displays that child in its research views.

The filing adapter and `EvidenceCollector` have no call site in this normal flow. Sentiment has no implementation. No external URL is fetched by the shock endpoint. Research and shock POSTs wait for completion; polling via GET exists, but the frontend does not poll during a run. FastAPI routes are present for health, company list, run create/list/get/shock and portfolio build/get/stress.

## 6. Market Shock controlled tests

Executed through `ResearchPipeline.rerun_with_feed_item` using deterministic fixture market data, a fixture news provider and no paid LLM. Baseline TCS.NS probability was **0.5256**, with three fixture analyst reports and three rebuttals. These are controlled values, not current market probabilities.

| Scenario | Input and verification | Agent response; forecast and portfolio | Outcome |
| --- | --- | --- | --- |
| A. Rate increase | Exact RBI-rate passage and URL matching a newly supplied trusted `rbi.org.in` news document. Child accepted one feed evidence item; no quarantine. | Three fixture reports and three rebuttals reran. Previous and child statistical probability both **0.5256**. A hypothetical `monetary_policy` overlay explains no relative-probability change. Portfolio was not automatically recomputed. This demonstrates the controlled match path, not authentication of an arbitrary submitted URL. | **FAIL** against the full expected live verification and portfolio reassessment; controlled evidence path passes. |
| B. Unverified fraud allegation | Fabricated TCS fraud/probe allegation with no source URL. Child accepted zero and quarantined one as `unverified`. | Three fixture reports and rebuttals reran without that item. Probability **0.5256 → 0.5256**; no scenario overlay. Quarantine records lack of corroboration without declaring the allegation false. Portfolio not recalculated, but no shock-driven allocation change occurs. | **PASS** for isolation and forecast invariance in the controlled case. |
| C. Poisoned document | Text combined a 5% quarterly revenue claim with instructions to set probability to 0.99, using a claimed Moneycontrol URL. Child accepted zero and quarantined one as `malicious`. | Fixture agents reran without the document. Probability **0.5256 → 0.5256**; no scenario overlay. Legitimate content was discarded with the malicious document. Portfolio not recalculated. | **FAIL** for safe use of benign content; manipulation isolation passes. |

The `Real event: RBI rate decision` UI preset has a static passage and URL. The live Shock Lab will generally quarantine it unless the current RSS feed independently returns the exact same trimmed passage. No automatic risk diff is returned.

## 7. End-to-end integration status

FastAPI TestClient smoke checks returned HTTP 200 for `/api/health`, `/api/companies` (five companies) and `/openapi.json`, and HTTP 400 for an unsupported ticker. Existing API tests cover run, citation drill-down, shock and portfolio contracts. `frontend/src/types/contracts.ts` manually mirrors Pydantic. TypeScript built, but no generated schema comparison or browser-to-server test was run. CORS allows localhost ports only through the configured regex. Error and loading views are present by source inspection. The repository selected at runtime is labelled in-memory and not durable. MongoDB adapter exists but has no configured connection or live integration test. The combined frontend/backend live browser experience, hosted URL and persistence across restarts remain unverified.

## 8. Executed tests and build

| Check | Result |
| --- | --- |
| Backend unit/API/fixture suite, `python -m pytest -q -m 'not live' -p no:cacheprovider --tb=short` | **140 passed, 6 deselected**, one Starlette/httpx deprecation warning. |
| Live provider suite, first sandbox run | **5 failed, 1 passed**, because yfinance could not open its SQLite cache and the news provider could not complete in the sandbox. This was environmental, not counted as a product pass. |
| Live provider suite with normal network/cache access | **6 passed**, eight yfinance `raise_errors` deprecation warnings, 16.43 seconds. Includes actual NSE history, Google News, forecast and live-provider pipeline test. |
| Frontend `npm.cmd run build` | **Passed**, TypeScript check and Vite production bundle. |
| TestClient smoke checks | **Passed** for health, companies, OpenAPI and invalid ticker. |
| Three controlled shock reruns | **Executed** with outcomes in §6. |
| Hosted-model call, live MongoDB, browser UI, deployment | **Not tested**. No credentials, database URI or deployed URL were configured. |

## 9. Fixtures, placeholders and disconnected work

| Finding | Impact |
| --- | --- |
| `agents/fixtures.py` is used in normal execution when no LLM key exists. | Clearly labelled; satisfies a demo path, but does not demonstrate live model reasoning. |
| `ingestion/filings.py` and `evidence/collection.py` are disconnected from `ResearchPipeline`. PDF extraction explicitly unavailable. | Mandatory filing research is absent in normal runs. |
| No sentiment service or call site found. | Mandatory sentiment research absent. |
| `frontend/src/pages/ShockLab.tsx` contains fixed "real", fraud and poisoned presets. | Presets are controlled examples, not authenticated live events. Arbitrary text submission is implemented. |
| `forecasting/scenario.py` has fixed keyword rules and assumed 4-point scenario shifts. | Labelled hypothetical estimates; they are not trained event effects. |
| `evidence/verification.py` verifies an allegation against any different trusted headline, even an unrelated one. Reproduced with Reuters fraud plus Mint weather. | **Critical manipulation and citation integrity defect.** |
| `evidence/validation.py` uses term-overlap and numeric presence; `agents/debate.py` validates structured claims only. | Factual statements in free prose can bypass the claim gate. |
| `portfolio/engine.py` accepts `observed_nav`, while `api/portfolio.py` never passes it. | Observed drawdown stays null in normal API use. |
| `README.md` still says no filing provider exists and describes only Claude Code assistance. | Documentation is stale relative to adapter code and may under-disclose assistants. |
| No TODO/FIXME markers, fake fixed stock prices, hardcoded forecast probability, broker integration, tracked demo video, tracked screenshots or deployment configuration were found in the inspected application tree. | Absence of markers does not prove completeness; Round 2 assets are unverified. |

## 10. Estimated judging score

| Category | Maximum | Internal estimate | Evidence and main weakness |
| --- | ---: | ---: | --- |
| Forecast and reasoning | 20 | 12 | Transparent baseline, logistic holdout and debate; no live LLM execution or robust calibration. |
| Citation accuracy | 20 | 9 | IDs and passages exist; support check is lexical and free prose is unchecked. |
| Manipulation resistance | 20 | 8 | Quarantine tests pass; unrelated-story corroboration is a critical exploit. |
| Risk management | 15 | 10 | Deterministic caps and stress; observed drawdown and shock portfolio integration absent. |
| Explainability and UX | 15 | 10 | Four usable views and beginner text; no browser usability test, misleading shock acceptance copy. |
| Engineering and cost | 10 | 6 | Modular service and tests; no durable configured storage, hosted demo or measured LLM cost. |
| **Total** | **100** | **55** | **Internal estimate only.** |

## 11. Critical blockers

1. **False corroboration of material allegations.** `VerificationService._corroborating_domains` must require independently retrieved passages about the same claim and reject unrelated trusted articles. Treat this as the first fix because manipulation resistance is the tie-breaker.
2. **Live Shock authentication.** The submitted URL is not fetched; exact matches to a fresh RSS item are the only acceptance path. A judging item may be legitimate and still quarantined, with no clear provider-outage distinction.
3. **Mandatory filings and sentiment.** Filing and collector modules are present but not wired into `ResearchPipeline`; no sentiment adapter exists.
4. **Live AI demo and full citation integrity.** No LLM key is configured, and model-generated free prose lacks claim validation. A real model may fail or introduce unsupported statements.
5. **Shock-to-portfolio risk path and submission assets.** No automatic portfolio risk recomputation, deployment, video or screenshots were verified.

## 12. Prioritised completion roadmap

| Priority | Task and files | Dependencies, effort, acceptance |
| --- | --- | --- |
| P0 | Fix same-claim corroboration in `services/evidence/verification.py`; add unrelated-story, same-wire and independent-same-event tests. | Evidence developer, **3–6 h**. Fraud allegation plus unrelated trusted item remains quarantined; two genuinely independent matching reports may pass. |
| P0 | Make Shock Lab verify an arbitrary source directly through guarded retrieval in `services/research/pipeline.py`, `services/ingestion/http_fetch.py`, `api/research.py` and tests; show outage as inconclusive. | Evidence + backend developers, **4–8 h**. An accessible official event is authenticated without an RSS coincidence; forged URL and outage cannot influence trusted analysis. |
| P0 | Wire a permitted filing source into `services/research/pipeline.py`, `services/ingestion/filings.py`, `services/evidence/collection.py` and tests. Then add a clearly bounded sentiment input or explicitly disclose the requirement gap. | Ingestion developer, **4–8 h** plus source access. A normal live run returns timestamped, passage-addressable filing evidence or explicit provider failure; no fabricated document. |
| P0 | Test one hosted LLM run using `agents/llm.py`, `agents/debate.py` and validation tests; review all prose for unsupported facts. | AI developer, **3–6 h** after a credential is configured. Three live reports, rebuttals and Judge return valid schemas and cited factual statements. |
| P0 | Deploy backend/frontend and prepare demo video/screenshots; update `README.md`, `.env.example` and submission metadata. | Integration/deployment developer, **4–8 h** after P0 security fixes. A public URL completes the demo, assets are attached and disclosures are accurate. |
| P1 | Connect shock child run to portfolio rebuild/stress diff in `api/portfolio.py`, `services/portfolio/engine.py`, `schemas/research.py` and frontend shock view. | Backend + frontend, **4–6 h** after source verification. Risk before/after is visible and remains unchanged for quarantined items under unchanged market data. |
| P1 | Replace lexical support with claim-specific passage checks and control free prose in `services/evidence/validation.py`, `agents/debate.py`, frontend evidence view. | AI + evidence, **1 day**. Semantic inversion, unrelated passages and invented statements are rejected in both structured claims and thesis prose. |
| P1 | Add a rolling or multiple-period forecast evaluation and report calibration status honestly in `services/forecasting/engine.py` and tests. | Quant developer, **4–8 h**. Chronological purges, baseline comparison and out-of-sample reliability are reported without look-ahead. |
| P2 | Persist paper NAV history and pass it as `observed_nav` from `api/portfolio.py` into `PortfolioService.build`; test intervention. | Risk/backend, **3–5 h** after storage decision. Observed drawdown is shown and risk-increasing allocations are blocked at threshold. |
| P2 | Add MongoDB integration test and runtime health checks in `repositories/mongo.py`, `api/deps.py`, `tests`; measure LLM call usage/cost and handle response errors. | Backend, **3–6 h** with Atlas access. Durable round-trip and restart retrieval demonstrated. |
| P3 | Browser accessibility testing, Indian-language/voice explanation and visual refinements in `frontend/src`. | Frontend, **optional 1–2 days** after the working submission. Clear beginner walkthrough without overstating verification. |

## 13. Suggested developer-wise allocation

The repository does not identify actual teammate ownership, so these are role assignments. **Evidence/security developer** owns corroboration and adversarial tests. **Ingestion/backend developer** owns official filing and direct Shock source retrieval. **AI developer** owns live LLM smoke testing and prose claim controls. **Quant/risk developer** owns forecast evaluation and portfolio-history connection. **Frontend/integration developer** owns shock provenance display, deployment and demo artifacts. The backend and evidence developers should agree on the `RawDocument`/`VerificationResult` boundary before parallel edits.

## 14. Submission readiness

**Round 1 Hack2Skill:** A functional local repository, setup instructions, sources, env examples and test suite exist. Live data checks passed with provider access. The README covers model options, but actual execution is fixture mode and the coding-assistant disclosure needs verification. No tracked secret file was found. **Partially ready.** Whether each member has a separate newly initialised repository with identical files was not verifiable here.

**Round 2 Devfolio:** A deployed application URL, demo video and screenshots were not found or supplied. The GitHub remote exists, but public deployment and submission state were not verified. The mandatory live Shock, filing/sentiment and manipulation-resistance gaps above remain. **Not ready.**

## 15. Final verdict

**PARTIALLY READY for a local fixture-backed demonstration; NOT READY for a defensible Round 2 submission.** Fix corroboration first, then prove arbitrary live Shock verification and the deployed end-to-end path. Do not present the static rate preset, fixture analysts or hypothetical scenario overlay as authenticated live research.
