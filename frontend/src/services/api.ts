import type {
  CompanyInfo,
  DependencyGraph,
  EvidenceImpact,
  AuditEvent,
  HealthResponse,
  Portfolio,
  PortfolioConstraints,
  ResearchRun,
  ShockResponse,
  StressResult,
} from "../types/contracts";

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
let demoMode = import.meta.env.VITE_USE_MOCKS === "true" || new URLSearchParams(window.location.search).get("demo") === "1";
export const isDemoMode = () => demoMode;
function activateDemoMode() {
  if (demoMode) return;
  demoMode = true;
  window.dispatchEvent(new Event("investiai:demo-mode"));
}

async function demoRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const { mockRequest } = await import("./mocks");
  return mockRequest<T>(path, init);
}

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (demoMode) return demoRequest<T>(path, init);
  let response: Response;
  try {
    const headers: Record<string, string> = {};
    if (init?.body) headers["Content-Type"] = "application/json";
    response = await fetch(`${BASE_URL}${path}`, {
      ...init,
      headers: { ...headers, ...(init?.headers as Record<string, string> | undefined) },
    });
  } catch {
    activateDemoMode();
    return demoRequest<T>(path, init);
  }

  if (!response.ok) {
    let code = "error";
    let message = `Request failed with status ${response.status}.`;
    try {
      const body = await response.json();
      if (body?.error) {
        code = body.error.code ?? code;
        message = body.error.message ?? message;
        if (body.error.detail) message += ` (${body.error.detail})`;
      } else if (Array.isArray(body?.detail)) {
        message = body.detail.map((d: { msg?: string }) => d.msg ?? "invalid input").join("; ");
        code = "validation_error";
      }
    } catch {
      /* keep the generic message */
    }
    throw new ApiError(response.status, code, message);
  }

  return (await response.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>("/api/health"),

  companies: (query?: string) =>
    request<CompanyInfo[]>(query?.trim() ? `/api/companies?q=${encodeURIComponent(query.trim())}` : "/api/companies"),

  createRun: (ticker: string, geminiApiKey?: string) =>
    request<ResearchRun>("/api/research/runs", {
      method: "POST",
      body: JSON.stringify({ ticker, ...(geminiApiKey ? { gemini_api_key: geminiApiKey } : {}) }),
    }),

  listRuns: () => request<ResearchRun[]>("/api/research/runs"),

  getRun: (runId: string) => request<ResearchRun>(`/api/research/runs/${runId}`),

  getResearchGraph: (runId: string) =>
    request<DependencyGraph>(`/api/research/runs/${runId}/graph`),

  getResearchAudit: (runId: string) =>
    request<AuditEvent[]>(`/api/research/runs/${runId}/audit`),

  getEvidenceImpact: (runId: string, evidenceId: string, portfolioId?: string) =>
    request<EvidenceImpact>(`/api/research/runs/${runId}/impact/${evidenceId}${portfolioId ? `?portfolio_id=${encodeURIComponent(portfolioId)}` : ""}`),

  injectShock: (runId: string, text: string, sourceUrl?: string, eventType?: string, geminiApiKey?: string, portfolioId?: string) =>
    request<ShockResponse>(`/api/research/runs/${runId}/shock`, {
      method: "POST",
      body: JSON.stringify({
        text,
        source_url: sourceUrl?.trim() ? sourceUrl.trim() : null,
        event_type: eventType?.trim() ? eventType.trim() : null,
        portfolio_id: portfolioId ?? null,
        ...(geminiApiKey ? { gemini_api_key: geminiApiKey } : {}),
      }),
    }),

  buildPortfolio: (
    runIds: string[],
    virtualCapital?: number,
    constraints?: PortfolioConstraints,
  ) =>
    request<Portfolio>("/api/portfolio", {
      method: "POST",
      body: JSON.stringify({
        run_ids: runIds,
        virtual_capital: virtualCapital ?? null,
        constraints: constraints ?? null,
      }),
    }),

  stressPortfolio: (portfolioId: string, shocks: { label: string; market_shock: number }[]) =>
    request<Portfolio>("/api/portfolio/stress", {
      method: "POST",
      body: JSON.stringify({ portfolio_id: portfolioId, shocks }),
    }),

  monitorPortfolio: (portfolioId: string) =>
    request<Portfolio>(`/api/portfolio/${portfolioId}/monitor`, { method: "POST" }),
};

export type { StressResult };
