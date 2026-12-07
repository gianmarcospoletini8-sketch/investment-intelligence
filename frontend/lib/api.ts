// Chiamate all'API FastAPI (inoltrate da Next su /api) e tipi delle risposte.

export interface Input {
  value: number;
  nature: string;
  source: string;
  note?: string | null;
}

export interface WatchItem {
  id: string;
  currency: string;
  sources: string[];
  subject: string | null;
  benchmark: string | null;
  peers: string[];
  valutabile: boolean;
}

export interface Prices {
  instrument: string;
  source: string | null;
  currency: string | null;
  adjustment: string | null;
  available_sources: string[];
  dates: string[];
  close: number[];
  last_date: string | null;
}

export interface Indicator {
  name: string;
  label: string;
  params: Record<string, number>;
  reference: string;
  lines: Record<string, (number | null)[]>;
  first_valid: string | null;
  stable_from: string | null;
  latest: Record<string, number | null>;
  latest_stable: boolean;
  reason: string | null;
}

export interface Technical {
  titolo: string;
  as_of: string;
  fonte: string;
  valuta: string;
  base_prezzi: string;
  benchmark: { id: string; fonte: string } | null;
  qualita_serie: { score: number; coverage: number; factors: Record<string, number>; reasons: string[] };
  regola_tempi: string;
  avvisi: string[];
  dates: string[];
  close: number[];
  indicators: Indicator[];
}

export interface Estimate {
  value: number;
  low: number | null;
  high: number | null;
  method: string;
}

export interface Coefficient {
  name: string;
  value: number;
  std_error: number;
  t_stat: number;
  p_value: number;
}

export interface FactorRegression {
  model: string;
  months: number;
  alpha_monthly: Coefficient;
  alpha_annual: number;
  betas: Coefficient[];
  r_squared: number;
  adj_r_squared: number;
  newey_west_lags: number;
  warnings: string[];
}

export interface Statistics {
  titolo: string;
  valuta: string;
  fonte: string;
  avvisi: string[];
  statistiche: {
    observations: number;
    start: string;
    end: string;
    annual_return: Estimate;
    annual_volatility: Estimate;
    sharpe: Estimate;
    sharpe_lo: Estimate;
    sortino: Estimate;
    max_drawdown: { depth: number; peak: string; trough: string; recovery: string | null; days_to_recover: number | null };
    skewness: number;
    excess_kurtosis: number;
    jarque_bera_p: number;
    risk_free_used: string;
    block_length: number;
    samples: number;
    warnings: string[];
  };
  fattori:
    | { motivo: string }
    | {
        regione: string;
        fonte: string;
        mesi_disponibili: number;
        ultimo_mese: string | null;
        regressioni: Record<string, FactorRegression | { motivo: string }>;
      };
}

export interface DcfResult {
  value_per_share: number;
  enterprise_value: number;
  equity_value: number;
  terminal_share: number;
  pv_explicit: number;
  pv_terminal: number;
  assumptions: {
    revenue_growth: number[];
    ebit_margin: number[];
    wacc: number;
    terminal_growth: number;
    terminal_roic?: number | null; // assente nei calcoli precedenti: era uguale al WACC
    sales_to_capital: number;
    rationale: string;
  };
  warnings: string[];
}

export interface Valuation {
  request: { instrument: string; subject: string; as_of: string; benchmark: string | null };
  currency: string;
  fiscal_year_end: string;
  inputs: Record<string, Input>;
  wacc: {
    cost_of_equity: number;
    after_tax_cost_of_debt: number;
    weight_equity: number;
    weight_debt: number;
    wacc: number;
    inputs: Record<string, Input | null>;
  };
  scenarios: {
    results: Record<"bear" | "base" | "bull", DcfResult>;
    price: Input | null;
    upside: Partial<Record<"bear" | "base" | "bull", number>>;
    expected_value_per_share: number | null;
  };
  implied_revenue_growth: number | null;
  // Assente nei calcoli precedenti al modello v2.
  market_implied?: {
    revenue_growth: number | null;
    ebit_margin: number | null;
    wacc: number | null;
    base_revenue_growth_avg: number;
    base_ebit_margin: number;
    base_wacc: number;
  } | null;
  sensitivity: { waccs: number[]; growths: number[]; grid: (number | null)[][] };
  ddm: { model: string; value_per_share: number; cost_of_equity: number } | null;
  ddm_reason: string | null;
  warnings: string[];
  disclaimer: string;
  calc_run_id: number | null;
}

export interface CompanyMultiples {
  name: string;
  fiscal_year_end: string;
  currency: string;
  price: number;
  values: Record<string, { value: number | null; reason: string | null }>;
}

export interface Comparables {
  as_of: string;
  target: CompanyMultiples;
  peers: CompanyMultiples[];
  excluded: Record<string, string>;
  stats: Record<string, { n: number; q1: number | null; median: number | null; q3: number | null; reason: string | null }>;
  implied: Record<string, { low: number | null; mid: number | null; high: number | null; reason: string | null }>;
  upside_at_median: Record<string, number>;
  warnings: string[];
  calc_run_id: number | null;
}

export interface Ratio {
  name: string;
  fiscal_year_end: string;
  value: string | null;
  formula: string;
  reason: string | null;
}

export interface Fundamentals {
  avvertenza: string;
  bilanci: { currency: string | null; years: { fiscal_year_end: string }[]; warnings: string[] };
  indici: Ratio[];
}

export interface CalcRunSummary {
  id: number;
  model_name: string;
  model_version: string;
  instrument: string | null;
  as_of: string | null;
  started_at: string;
  status: string;
}

export interface CalcRun extends CalcRunSummary {
  params: Record<string, unknown>;
  input_hash: string;
  output: Record<string, unknown>;
}

export interface Affermazione {
  testo: string;
  evidenze: string[];
  natura: "dato" | "calcolo" | "ipotesi" | "interpretazione";
}

export interface AnalisiAI {
  sintesi: Affermazione[];
  punti_di_forza: Affermazione[];
  punti_deboli: Affermazione[];
  scenari: Affermazione[];
  rischi: Affermazione[];
  da_monitorare: Affermazione[];
  limiti_dei_dati: Affermazione[];
  confidenza: "bassa" | "media" | "alta";
  motivazione_confidenza: Affermazione;
}

export interface Evidence {
  id: string;
  label: string;
  value: number | null;
  text: string;
  nature: string;
  category: "dato" | "calcolo" | "ipotesi";
  source: string;
  calc_run_id: number;
}

export interface Violation {
  where: string;
  rule: string;
  detail: string;
}

export interface Analysis {
  id: number;
  calc_run_id: number;
  created_at: string;
  model: string;
  status: "validated" | "partial" | "rejected" | "refused" | "error";
  cost_usd: number;
  input_tokens: number;
  output_tokens: number;
  disclaimer: string;
  output?: AnalisiAI | null;
  validation?: {
    final: { violations: Violation[]; statements_checked: number; numbers_checked: number } | null;
    attempts: number;
    error: string | null;
    confidence_ceiling: string;
    confidence_reasons: string[];
  };
  evidence?: { evidence: Evidence[]; calc_run_ids: number[] };
}

export interface AiStatus {
  configured: boolean;
  model: string;
  effort: string;
  monthly_budget_usd: number;
  spent_this_month_usd: number;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "Backend non raggiungibile: e' avviato Docker?");
  }
  if (!res.ok) {
    let detail = `errore ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* risposta non JSON */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const q = (params: Record<string, string | number | undefined | null>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") s.set(k, String(v));
  const out = s.toString();
  return out ? `?${out}` : "";
};

export const api = {
  watchlist: () => call<WatchItem[]>("/watchlist"),
  prices: (id: string, days = 730, asOf?: string) =>
    call<Prices>(`/instruments/${encodeURIComponent(id)}/prices${q({ days, as_of: asOf })}`),
  technical: (id: string, asOf?: string) =>
    call<Technical>(`/instruments/${encodeURIComponent(id)}/technical${q({ as_of: asOf })}`),
  statistics: (id: string, asOf?: string) =>
    call<Statistics>(`/instruments/${encodeURIComponent(id)}/statistics${q({ as_of: asOf })}`),
  fundamentals: (id: string, asOf?: string) =>
    call<Fundamentals>(`/instruments/${encodeURIComponent(id)}/fundamentals${q({ as_of: asOf })}`),
  valuate: (id: string, asOf?: string, erp?: number) =>
    call<Valuation>(`/instruments/${encodeURIComponent(id)}/valuation${q({ as_of: asOf, erp })}`, { method: "POST" }),
  multiples: (id: string, asOf?: string) =>
    call<Comparables>(`/instruments/${encodeURIComponent(id)}/multiples${q({ as_of: asOf })}`, { method: "POST" }),
  calcRuns: (params: { instrument?: string; model?: string; limit?: number } = {}) =>
    call<CalcRunSummary[]>(`/calc-runs${q(params)}`),
  calcRun: (id: number) => call<CalcRun>(`/calc-runs/${id}`),
  aiStatus: () => call<AiStatus>("/ai/status"),
  analyses: (calcRunId?: number) => call<Analysis[]>(`/analyst${q({ calc_run_id: calcRunId })}`),
  analysis: (id: number) => call<Analysis>(`/analyst/${id}`),
  analyze: (calcRunId: number, comparablesRunId?: number | null) =>
    call<Analysis>("/analyst", {
      method: "POST",
      body: JSON.stringify({ calc_run_id: calcRunId, comparables_run_id: comparablesRunId ?? null }),
    }),
};
