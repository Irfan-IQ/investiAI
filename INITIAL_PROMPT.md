# Initial coding-agent prompt

You are the lead implementation agent for our PromptWaves hackathon project, an autonomous evidence-driven Indian stock research desk. Read AGENTS.md in the repository root completely before making changes. Treat it as the engineering contract. The immediate goal is a working Round 1 vertical slice, not the entire final roadmap.

First inspect the repository, existing code, git status, available runtimes and dependency configuration. Preserve existing work. Briefly state your implementation plan, then execute it without waiting for approval unless a destructive change, paid service or missing essential credential requires a decision.

## Implement in this order
1. Scaffold the modular FastAPI backend and React/Vite/TypeScript frontend if absent. Add .env.example, .gitignore, README and reproducible setup commands. Define shared Pydantic/TypeScript contracts and API routes first.
2. Implement market data adapter for NSE tickers and NIFTY 50 benchmark using yfinance where permitted. Start with TCS.NS and a small configurable company universe. Retrieve timestamped historical observations, calculate basic returns/volatility and handle failures honestly. Add filing/news ingestion interfaces and at least one working permitted source path; do not fabricate content or silently replace live data with fixtures.
3. Implement evidence records, passage extraction, provenance and verification/quarantine logic. Reject unknown evidence IDs and unsupported numeric claims. Treat external text as untrusted. Add tests for unverified allegations, duplicate hype and prompt injection. Never allow external text to grant agent permissions.
4. Implement provider-agnostic LLM adapter with structured outputs. Run Bull, Bear and Quant in parallel, then one rebuttal round and separate Judge. Validate outputs and citations before publishing. If API credentials are absent, support explicitly labelled fixture mode for development tests; do not pretend mock agents are live.
5. Implement a transparent empirical historical forecast baseline for 20-session benchmark outperformance with sample size and limitations. Do not invent probabilities. Keep the interface ready for later logistic regression and out-of-sample validation.
6. Implement deterministic paper portfolio constraints and basic stress tests. Use residual cash when necessary. Support multiple research runs through the API, even if the initial demo analyses only one company. Track simulated drawdown separately from hypothetical stress loss.
7. Implement arbitrary feed item injection and research rerun. Store previous and new run IDs, quarantine unsupported items, and show evidence/forecast/risk changes. Never hardcode outcomes based on scenario names. Preserve forecast for quarantined items when other inputs are unchanged.
8. Build a minimal functional UI: company selector, research progress, agent reports/rebuttals, judge thesis, clickable evidence, forecast, paper portfolio and Shock Lab. Prioritise working interactions and error states over animations.

## Execution rules
- Keep the system runnable after each milestone. Prefer small modules and simple interfaces.
- Use a single backend service. No authentication, brokerage, complex infrastructure or unnecessary dependencies.
- Use environment variables for credentials; never print or commit secrets.
- Do not spend time on optional features until the vertical slice works.
- Use tests/fixtures for deterministic checks, clearly distinguish them from live integration tests.
- If a provider is blocked, report the exact blocker, implement the adapter and continue with labelled fixtures. Do not claim the live requirement is satisfied until verified.
- Do not push, deploy, overwrite teammate changes or make destructive git operations.

## Definition of done for this session
A user can start research for a supported NSE company, inspect three analyst perspectives and a judge thesis, trace factual claims to evidence, view a probability with method/horizon, inspect a constraint-checked simulated portfolio, and inject a custom feed item to rerun analysis with an audit trail. Any incomplete live integration must be explicitly identified.

Run backend tests and frontend production build. If possible run a local end-to-end smoke test. Update README with exact startup commands, environment variables, data sources and terms, model/provider disclosure, AI coding assistant disclosure, implemented features and limitations.

At the end report: files changed, architecture decisions, commands executed and results, working features, remaining blockers, and the next three highest-priority tasks. Do not claim untested features are complete.

Start now by inspecting the repository and implementing the smallest working vertical slice.
