# InvestiAI

### Find the signal. Ignore the noise.

InvestiAI is our evidence-led research desk for Indian equities, built for PromptWaves 2026 and its **Signal in the Noise** challenge. It gathers market observations and source documents, challenges them through independent analyst views, publishes a testable forecast, and builds a constrained **paper** portfolio. Readers can open the passage behind a claim and see which inputs were rejected.

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Open%20InvestiAI-6847d4)](https://investi-ai-tau.vercel.app) [![Watch Demo Video](https://img.shields.io/badge/Watch%20Demo-YouTube-dc3959)](https://www.youtube.com/watch?v=FIEOKa_2MOI) ![React](https://img.shields.io/badge/React%20%2B%20Vite-Frontend-51bfd5) ![FastAPI](https://img.shields.io/badge/FastAPI-Python%20API-23977a)

[![InvestiAI research desk showing the research pipeline in demo mode](frontend/screenshots/71eb66b7-235e-4a52-be90-4fd42e0e7a5d.jpg)](https://investi-ai-tau.vercel.app)

*Research desk preview from the browser demo. The live research workflow retrieves source records and can use a hosted model when a key is configured.*

> **Educational research and paper trading only.** InvestiAI does not give investment advice, place orders or promise returns. Market prices are delayed. A probability is an estimate with stated limitations, not a guarantee.

## The problem

The PromptWaves Participant Handbook asks teams to build an AI research desk that can work with Indian market data while resisting rumours, unsupported claims and hidden instructions. First-time investors often see a convincing headline before they see its source. A polished summary can be misleading if its numbers are invented, its citations are vague, or a planted story changes the conclusion.

Our response was to make **verification visible**. The app distinguishes a retrieved source from an unverified feed item, shows the exact passage used for a factual claim, and keeps the statistical forecast separate from an event-based hypothetical scenario. Judges can submit an arbitrary item in Market Shock Lab and see whether it was admitted or quarantined.

## What we built

1. Choose a supported NSE company and run research. The backend requests adjusted stock and NIFTY 50 history, attributed news, and any discoverable official filing. The configured company names are real NSE-listed issuers; the filing discovery service currently has official investor-page starting points for five of them. Each retrieved record carries source and retrieval metadata.
2. Evidence checks inspect provenance, duplication, corroboration, suspicious promotion and prompt injection. Unverified or malicious items are quarantined before the analysts receive context.
3. Bull, Bear and Quant analysts produce separate reports, challenge one another in a bounded rebuttal round, and pass their arguments to a separate Judge. Claims are checked against retrieved evidence IDs and supporting passages before publication.
4. A deterministic forecasting engine estimates whether the stock will outperform NIFTY 50 over the next **20 trading sessions**. It reports method, sample size, a chronological validation result, Brier score comparisons and limitations. If history is insufficient, it says so.
5. The paper portfolio engine enforces position, sector, cash and drawdown rules independently of the language model. It reports exposures, simulated history, observed paper NAV marks when available, and hypothetical stress losses.
6. Market Shock Lab accepts new text and an optional source URL. A verified event can trigger a fresh research run and linked portfolio reassessment. A rejected item stays out of trusted forecast and allocation inputs. The previous run remains available for comparison.

### Features you can inspect

| Area | What the app exposes |
| --- | --- |
| Research desk | Research stages, timestamps, source counts, delayed market observation, forecast direction, probability and diagnostics. |
| Debate and evidence | Three analyst reports, one rebuttal round, Judge thesis, citation drill-down, source passages and a claim-to-evidence graph. |
| Rejected Sources | Quarantined items with reasons, including duplicate hype, uncorroborated allegations and prompt injection flags. |
| Market Shock Lab | Arbitrary submitted feed items, verification outcome, before/after research, counterfactual handling and optional portfolio reassessment. |
| Paper Portfolio | Long-only weights, position and sector caps, cash reserve, drawdown monitoring, stress tests and constraint violations. |
| Explain | Beginner-language thesis, uncertainty, a visible glossary, browser speech synthesis when available and risk disclosure. Hindi output appears only if the API provides a translation. |
| Interface | Responsive workspace, keyboard command palette, accessible navigation, reduced-motion intro and light/dark theme switch. |

## PromptWaves requirement coverage

The handbook lists eight required capabilities and a live Market Shock judging round. **Implemented** below means the path exists in this repository and has offline coverage; it does not imply every external provider or hosted model has been validated in the deployed environment.

| Hackathon requirement | InvestiAI implementation | Status |
| --- | --- | --- |
| Research filings, prices, news and sentiment | Adjusted NSE/NIFTY history via yfinance, Google News RSS headline/summary ingestion, deterministic sentiment over verified evidence, and official filing discovery from five real company investor sites; explicit filing URLs are also supported. | **Partial in source coverage:** automatic filing discovery is limited to those five starting sites, and current site availability varies. |
| Three or more debating agents and a Judge | Independent Bull, Bear and Quant reports, one cross-examination round, separate Judge thesis. | **Implemented in code;** live hosted-model behavior needs credentialed validation. |
| Directional probability and horizon | Stock-versus-NIFTY 50 outperformance probability over 20 trading sessions, with method and validation diagnostics. | **Implemented;** base-rate output is labelled unvalidated when a model does not beat it. |
| Source every factual claim | Evidence IDs link to document URL, passage, locator and timestamps; unsupported IDs, numbers and passages are rejected. | **Implemented with heuristic support checks;** a citation is inspectable, not proof that the source is true. |
| Reject rumours, hype and manipulation | Provenance checks, duplicate/syndication detection, corroboration checks, injection flags and quarantine before analyst context. | **Implemented with limits;** no automated defence catches every attack. |
| Risk-managed paper portfolio | Deterministic long-only allocation, position/sector/cash constraints, drawdown intervention and stress scenarios. | **Implemented;** no broker or real-trade path. |
| Explain to a beginner | Plain-language summary, uncertainty, glossary, source drill-down and optional browser voice. | **Implemented;** Indian-language text requires a backend translation, which is not guaranteed. |
| Stay within guardrails | Educational disclosure, paper-only workflow, no promised returns and distinct labels for live, fixture and hypothetical outputs. | **Implemented in code and UI.** |
| Live Market Shock judging | Judges can submit arbitrary text and an optional URL, then rerun verification and research with a before/after audit. | **Implemented in code;** deployed provider behavior has not been independently verified here. |

## Beyond the brief

- **Evidence lineage:** the dependency graph connects published claims to passages; impact and audit APIs show which conclusions might need review if a source is questioned.
- **Honest counterfactuals:** Shock Lab shows the actual accepted or rejected path without inventing an outcome for an unverified event. Rejected inputs can reuse a previous validated debate only when trusted inputs have not changed.
- **Research sufficiency:** qualitative confidence diagnostics can abstain from a firm thesis when evidence is thin. This is not a calibrated confidence probability.
- **Forecast discipline:** the optional logistic model uses lagged features, chronological validation and a horizon-sized purge. The historical base rate remains visible, and hypothetical scenario rules are labelled separately.
- **Portfolio reassessment:** an accepted shock can produce before/after allocations, exposure and stress results while enforcing the same constraints. Paper NAV monitoring distinguishes observed marks from hindsight simulation.
- **Operational controls:** bounded model requests, retries, concurrent research admission and API rate limits help keep the demo within provider quotas.

## Video demonstration

[![Watch the InvestiAI demonstration on YouTube](https://img.youtube.com/vi/FIEOKa_2MOI/hqdefault.jpg)](https://www.youtube.com/watch?v=FIEOKa_2MOI)

The [demo video](https://www.youtube.com/watch?v=FIEOKa_2MOI) presents the application and its research workflow. The YouTube link and thumbnail were supplied by the team; their current availability could not be checked from this environment.

## Application showcase

The five images below are product captures. The research, debate and shock screenshots were taken in browser demo mode and illustrate the interface; they are not live research results.

| Landing page | Debate and citations |
| --- | --- |
| ![InvestiAI light landing page](frontend/screenshots/3276fb5a-bb24-40b9-a493-f3e74bf8e685.jpg) | ![Bull and Bear analyst debate in the workspace](frontend/screenshots/b37e7d59-c9f6-4aa5-8cfb-af06ebc6bef6.jpg) |
| Start research or open Market Shock Lab from the landing page. | Compare independent analyst cases and inspect supported claims. |

| Market Shock Lab | Dark mode |
| --- | --- |
| ![Quarantined event with unchanged before and after forecast](frontend/screenshots/9ee7574b-e1af-4e2c-b05a-92c60b0759d8.jpg) | ![InvestiAI landing page in dark mode](frontend/screenshots/d7629e5a-e635-421f-9f99-12c3740c99c3.jpg) |
| A quarantined item leaves the trusted forecast unchanged. | The same landing workflow in the switchable dark theme. |

The main research desk preview appears at the top of this README.

## Architecture

```mermaid
flowchart LR
  User[Browser user / judge] --> UI[React + Vite frontend]
  UI -->|JSON over HTTP| API[FastAPI routes]
  API --> Pipeline[Research orchestrator]
  Pipeline --> Market[yfinance: stock + NIFTY history]
  Pipeline --> News[Google News RSS]
  Pipeline --> Filings[Official filing pages / explicit URLs]
  Market --> Verify[Evidence verification and quarantine]
  News --> Verify
  Filings --> Verify
  Verify --> Debate[Bull / Bear / Quant, rebuttals, Judge]
  Debate --> LLM[Hosted LLM adapter or labelled fixtures]
  Verify --> Forecast[Statistical forecast + labelled scenario]
  Forecast --> Portfolio[Deterministic paper portfolio + risk]
  Debate --> Pipeline
  Forecast --> Pipeline
  Portfolio --> Pipeline
  Pipeline --> Repo[Repository interface]
  Repo --> Mongo[(MongoDB Atlas if configured)]
  Repo --> Memory[(In-memory development store)]
  Pipeline --> API
  API --> UI
```

The frontend renders API data and does not compute forecast probabilities or portfolio weights. FastAPI coordinates provider adapters and domain services. Evidence verification gates the agent context; the statistical and portfolio engines calculate their own numbers. MongoDB is optional in development, but a production deployment should configure durable storage and check `/api/health` before use.

### Data, models and limitations

| Component | Current implementation | Practical limit |
| --- | --- | --- |
| Prices | yfinance adjusted end-of-day history for NSE tickers and `^NSEI`. | Delayed data, provider terms and availability apply; no live quote stream. |
| News | Google News India RSS with publisher attribution. | Headline and RSS-summary depth; full article bodies are not claimed. |
| Filings | Official company or exchange HTTPS pages; bounded PDF/HTML extraction. | Automatic discovery starts from five company investor pages. Blocked, changed or scanned documents may be unavailable. |
| Sentiment | Deterministic analysis over retained evidence. | A text signal is not a verified financial fact. |
| Agents | Provider-agnostic HTTP adapter for Anthropic, OpenAI and Gemini; deterministic fixtures without a key. | Hosted output and provider costs need live validation; fixtures are clearly marked. |
| Forecast | Empirical base rate; logistic regression only when it improves holdout Brier score after chronological validation and a 20-session purge. | One holdout and overlapping windows limit calibration claims. Insufficient data returns unavailable. |
| Portfolio | Deterministic allocation, drawdown tracking and hypothetical stress shocks. | Paper results do not represent executed trades or guaranteed protection. |
| Storage | MongoDB Atlas through `MONGODB_URI`, otherwise process-local development memory. | In-memory runs disappear on restart. |

Data providers retain their own terms of use. InvestiAI shows retrieval times and labels the active research mode so users can distinguish live source retrieval from browser demonstration data.

## Run locally

**Prerequisites:** Python 3.11+ and Node.js 20+ with npm. Clone the repository to your machine, then run these commands from its root.

```bash
git clone <your-repository-url>
cd <cloned-repository>
```

Start the backend:

```bash
cd backend
python -m venv .venv
# macOS / Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

In another terminal, start the frontend:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite address (usually `http://localhost:5173`). The API is at `http://127.0.0.1:8000`; interactive endpoint documentation is at `/docs` on that host.

Configuration is optional for local fixture mode. Copy the root [`.env.example`](.env.example) to `backend/.env` if you need model keys, MongoDB or limits. For a non-default API address, create `frontend/.env.local` containing `VITE_API_BASE_URL=http://127.0.0.1:8000` with your actual port. Set `VITE_USE_MOCKS=true` there, or use `?demo=1`, for a **fictional browser-only demo**. The UI can also switch to labelled demo data after a network failure; check the mode label before interpreting results.

For model-generated Bull, Bear, Quant and Judge reports, set `LLM_PROVIDER` and its matching server-side key (for example `LLM_PROVIDER=gemini` with `GEMINI_API_KEY`). Without a key, the backend uses visibly labelled deterministic reports for development; those are not model output. The UI also accepts a Gemini key for the current browser tab and sends it with new research or shock requests. Do not commit credentials or put them in frontend build variables.

Run the deterministic backend tests and frontend checks without paid model calls:

```bash
cd backend
python -m pytest -p no:cacheprovider -m "not live" -q
cd ../frontend
npm run build
npm run lint
```

The last recorded backend release gate in [`FINAL_AUDIT.md`](FINAL_AUDIT.md) was **201 passed, 6 live-provider tests deselected**. That is a historical audit result, not a fresh test run for this README edit.

## Deployment

The team supplied these deployment addresses:

- **Frontend, Vercel:** https://investi-ai-tau.vercel.app
- **Backend, Render:** https://investiai-vguu.onrender.com
- **Health endpoint:** https://investiai-vguu.onrender.com/api/health

The Vite frontend sends JSON requests to the FastAPI backend using `VITE_API_BASE_URL`. Set that frontend build variable to the Render API origin, without a trailing `/api`, and allow the exact Vercel origin in backend `CORS_ORIGINS`. On the backend, configure `APP_ENVIRONMENT=production`, `MONGODB_URI` and `MONGODB_DATABASE`; model keys and API budgets are optional environment variables. [`backend/Dockerfile`](backend/Dockerfile) supplies a one-worker API container and a health check. With no configured MongoDB, development uses memory; a configured but unavailable production MongoDB fails health checking.

The application and video URLs were provided for the submission, but external access could not be confirmed while editing this README. Before judging, open the frontend, `/api/health`, one real research run, and the video from a public network. A live hosted-model and current filing-site check also remain necessary; this documentation edit makes no paid API calls.

## What we would improve next

Broader official filing discovery beyond the five configured investor-page starters, deeper article access where licensing permits, and a longer walk-forward forecast evaluation would make the research stronger. These are **future work**, not features claimed for this submission. Shared gateway quotas and authentication would be needed for a larger public deployment.

## Developers and AI assistance

**Developers:** Adhitya R · Siddharth Krishna S · Irfan Ul Haq N

OpenAI Codex and Claude Code assisted development and review in selected areas. Models, data sources and fixture behavior are disclosed above, as required by the PromptWaves handbook.
