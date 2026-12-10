/**
 * Mirrors backend/app/schemas. Keep both sides in step when a contract changes.
 */

export type Mode = "live" | "fixture";
export type SourceType = "market_observation" | "news" | "filing" | "feed_item";
export type VerificationStatus = "verified" | "unverified" | "contradicted" | "malicious";
export type ClaimKind = "fact" | "inference";
export type ValidationStatus =
  | "supported"
  | "unsupported"
  | "unknown_evidence"
  | "numeric_mismatch";
export type AgentRole = "bull" | "bear" | "quant" | "judge";
export type RunStatus = "pending" | "running" | "complete" | "failed" | "partial";
export type CalibrationStatus = "unvalidated" | "backtested" | "unavailable";

export interface Locator {
  page: number | null;
  section: string | null;
  row: string | null;
  date: string | null;
}

export interface Provenance {
  provider: string;
  publisher: string | null;
  publisher_domain: string | null;
  mode: Mode;
  retrieval_note: string | null;
}

export interface Evidence {
  id: string;
  ticker: string;
  source_type: SourceType;
  source_url: string | null;
  document_title: string;
  published_at: string | null;
  retrieved_at: string;
  passage: string;
  locator: Locator;
  content_hash: string;
  verification_status: VerificationStatus;
  verification_reasons: string[];
  provenance: Provenance;
  injection_flags: string[];
  origin_id: string | null;
}

export interface QuarantinedItem {
  id: string;
  ticker: string | null;
  source_type: SourceType;
  source_url: string | null;
  document_title: string;
  passage: string;
  verification_status: VerificationStatus;
  reasons: string[];
  injection_flags: string[];
  origin_id: string | null;
  quarantined_at: string;
}

export interface Claim {
  id: string;
  text: string;
  evidence_ids: string[];
  kind: ClaimKind;
  validation_status: ValidationStatus;
  validation_reason: string | null;
}

export interface AgentReport {
  id: string;
  role: AgentRole;
  claims: Claim[];
  arguments: string[];
  counterarguments: string[];
  uncertainty: string;
  proposed_outlook: string;
  mode: Mode;
  model_name: string | null;
}

export interface Rebuttal {
  id: string;
  role: AgentRole;
  responds_to: AgentRole;
  points: string[];
  concessions: string[];
  mode: Mode;
}

export interface Thesis {
  id: string;
  summary: string;
  beginner_explanation: string;
  beginner_explanation_hi?: string | null;
  key_disagreements: string[];
  uncertainty: string;
  supporting_claims: Claim[];
  outlook: string;
  mode: Mode;
  model_name: string | null;
}

export interface ForecastDiagnostics {
  sample_size: number;
  positive_cases: number;
  lookback_trading_days: number;
  base_rate: number | null;
  brier_score: number | null;
  baseline_brier_score: number | null;
  model_brier_score: number | null;
  training_rows: number | null;
  validation_rows: number | null;
  training_positive_rate: number | null;
  validation_positive_rate: number | null;
  validation_mean_probability: number | null;
  validation_calibration_gap: number | null;
  stock_lookback_return: number | null;
  benchmark_lookback_return: number | null;
  relative_lookback_return: number | null;
  uncertainty_note: string | null;
  validation_scheme: string | null;
  purge_trading_days: number | null;
}

export interface Forecast {
  id: string;
  event: string;
  benchmark: string;
  horizon_trading_days: number;
  probability: number | null;
  direction: "outperform" | "underperform" | "undetermined" | "unavailable";
  method: string;
  calibration_status: CalibrationStatus;
  as_of: string;
  evidence_ids: string[];
  limitations: string[];
  diagnostics: ForecastDiagnostics | null;
  available: boolean;
  unavailable_reason: string | null;
}

export interface ScenarioAdjustment {
  id: string;
  label: string;
  direction: "positive" | "negative" | "ambiguous";
  rationale: string;
  rule_applied: string;
  baseline_probability: number | null;
  scenario_probability: number | null;
  evidence_ids: string[];
  is_hypothetical: boolean;
}

export interface MarketObservation {
  ticker: string;
  as_of: string;
  session_date: string;
  last_close: number;
  previous_close: number | null;
  currency: string;
  return_1d: number | null;
  return_5d: number | null;
  return_20d: number | null;
  return_60d: number | null;
  volatility_20d_annualised: number | null;
  relative_return_20d: number | null;
  benchmark: string;
  benchmark_return_20d: number | null;
  volume: number | null;
  sample_rows: number;
  provider: string;
  mode: Mode;
  is_delayed: boolean;
  data_note: string;
}

export interface StageStatus {
  name: string;
  status: string;
  detail: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface FeedItem {
  id: string;
  ticker: string | null;
  text: string;
  source_url: string | null;
  submitted_at: string;
  event_type: string | null;
}

export interface ResearchRun {
  id: string;
  ticker: string;
  company_name: string | null;
  sector: string | null;
  status: RunStatus;
  mode: Mode;
  observation: MarketObservation | null;
  evidence: Evidence[];
  quarantined_items: QuarantinedItem[];
  agent_reports: AgentReport[];
  rebuttals: Rebuttal[];
  thesis: Thesis | null;
  forecast: Forecast | null;
  scenario: ScenarioAdjustment | null;
  injected_items: FeedItem[];
  warnings: string[];
  stages: StageStatus[];
  previous_run_id: string | null;
  filing_urls: string[];
  debate_fingerprint: string | null;
  dependency_graph: DependencyGraph | null;
  confidence: ConfidenceDiagnostics | null;
  execution_metrics: ExecutionMetrics;
  audit_events: AuditEvent[];
  created_at: string;
  updated_at: string;
  disclosure: string;
}

export interface RunDiff {
  previous_run_id: string;
  new_run_id: string;
  evidence_added: number;
  evidence_removed: number;
  items_quarantined: number;
  previous_probability: number | null;
  new_probability: number | null;
  probability_delta: number | null;
  previous_volatility_20d_annualised?: number | null;
  new_volatility_20d_annualised?: number | null;
  probability_changed: boolean;
  explanation: string[];
}

export interface ShockResponse {
  run: ResearchRun;
  diff: RunDiff;
  previous_run: ResearchRun;
  item: FeedItem;
  portfolio_reassessment: PortfolioReassessment | null;
  counterfactual: ShockCounterfactual | null;
}

export interface SourcePassage {
  evidence_id: string;
  source_url: string | null;
  document_title: string;
  passage: string;
  locator: Locator;
  content_hash: string;
  verification_status: VerificationStatus;
}

export interface ClaimDependency {
  claim_id: string;
  claim_text: string;
  originating_agent: AgentRole;
  sources: SourcePassage[];
  downstream_ids: string[];
}

export interface DependencyGraph {
  claims: ClaimDependency[];
  forecast_evidence_ids: string[];
  scenario_evidence_ids: string[];
  note: string;
}

export interface ConfidenceDiagnostics {
  assessment: string;
  abstain: boolean;
  verified_documents: number;
  quarantined_items: number;
  independent_publishers: number;
  stale_or_undated_documents: number;
  opposing_outlooks: boolean;
  calibration_status: string | null;
  conflicting_evidence_ids: string[];
  reasons: string[];
  note: string;
}

export interface ExecutionMetrics {
  elapsed_ms: number;
  debate_cache_hit: boolean;
  llm_requests: number;
  estimated_tokens: number;
  note: string;
}

export interface AuditEvent {
  run_id: string | null;
  at: string;
  stage: string;
  decision: string;
  detail: string;
  evidence_ids: string[];
}

export interface EvidenceImpact {
  run_id: string;
  evidence_id: string;
  claim_ids: string[];
  thesis_may_depend: boolean;
  forecast_depends: boolean;
  scenario_depends: boolean;
  portfolio_ids: string[];
  note: string;
}

export interface ShockPath {
  label: string;
  research_run_id: string;
  statistical_probability: number | null;
  hypothetical_scenario_probability: number | null;
  portfolio_id: string | null;
}

export interface ShockCounterfactual {
  accepted_path: ShockPath | null;
  rejected_path: ShockPath | null;
  affected_evidence_ids: string[];
  affected_position_tickers: string[];
  limitations: string[];
}

export interface PortfolioConstraints {
  max_position_weight: number;
  max_sector_weight: number;
  min_cash_weight: number;
  drawdown_intervention: number;
  long_only: boolean;
  min_probability: number;
}

export interface Holding {
  ticker: string;
  sector: string;
  weight: number;
  value: number;
  shares: number;
  reference_price: number;
  probability: number | null;
  run_id: string | null;
}

export interface RiskMetrics {
  gross_exposure: number;
  cash_weight: number;
  largest_position_weight: number;
  largest_sector_weight: number;
  concentration_hhi: number;
  observed_drawdown: number | null;
  observed_drawdown_note: string | null;
  simulated_drawdown: number | null;
  simulated_drawdown_note: string | null;
  drawdown_breached: boolean;
}

export interface ConstraintViolation {
  constraint: string;
  detail: string;
  severity: string;
}

export interface StressResult {
  label: string;
  hypothetical_loss_value: number;
  hypothetical_loss_pct: number;
  per_holding: Record<string, number>;
  note: string;
}

export interface StressShock {
  label: string;
  ticker_shocks: Record<string, number>;
  market_shock: number | null;
}

export interface PaperNavMark {
  as_of: string;
  value: number;
  provider: string;
}

export interface Portfolio {
  id: string;
  virtual_capital: number;
  holdings: Holding[];
  cash: number;
  sector_exposure: Record<string, number>;
  constraints: PortfolioConstraints;
  risk_metrics: RiskMetrics;
  violations: ConstraintViolation[];
  stress_results: StressResult[];
  stress_shocks: StressShock[];
  run_ids: string[];
  previous_portfolio_id: string | null;
  paper_starting_capital: number | null;
  paper_nav_history: PaperNavMark[];
  notes: string[];
  as_of: string;
}

export interface PortfolioReassessment {
  event_accepted: boolean;
  previous: Portfolio;
  current: Portfolio;
  explanation: string[];
}

export interface CompanyInfo {
  ticker: string;
  name: string;
  sector: string;
  news_query: string;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  at: string;
  benchmark: string;
  horizon_trading_days: number;
  market_data_provider: string;
  market_data_is_realtime: boolean;
  news_provider: string;
  agents: { mode: Mode; provider: string | null; model: string | null; note: string };
  storage: { backend: string; durable: boolean };
  disclosure: string;
}
