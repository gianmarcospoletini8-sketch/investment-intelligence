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
  tipo?: "titolo" | "etf" | "indice";
  nome?: string | null;
  settore?: string | null;
  paese?: string | null;
  titoli_collegati?: number;
  in_modello_etf?: boolean;
  aggiunto?: boolean;
}

// --- elenco generale di titoli, ETF e indici (ADR 0034) ---

export interface GeneralItem {
  id: string;
  nome: string | null;
  tipo: "titolo" | "etf" | "indice";
  gruppo: string | null;
  origine: "watchlist" | "universo_storico" | "etf_europei";
  in_watchlist: boolean;
  aggiunto: boolean;
  aggiungibile: boolean;
  motivo: string | null;
  valuta: string;
  dati_al: string | null;
  nota: string | null;
  stato?: string;
  valutabile: boolean;
  concorrenti: string[];
  isin?: string | null;
  simboli?: string[];
  etichette?: string[];
}

export interface FirstRunStep {
  chiave: string;
  titolo: string;
  fatto: boolean;
  obbligatorio: boolean;
  perche: string;
  come: string | null;
  link: string | null;
}

export interface FirstRun {
  passi: FirstRunStep[];
  fatti: number;
  totale: number;
  pronto: boolean;
  mancano_obbligatori: string[];
}

export interface BrokerPosition {
  chiave: string;
  id: string | null;
  isin: string | null;
  ticker: string | null;
  nome: string | null;
  valuta: string;
  quantita: number;
  costo_medio: number | null;
  costo_totale: number;
  realizzato: number;
  operazioni: number;
  prima: string;
  ultima: string;
  aperta: boolean;
  avvisi: string[];
  prezzo_attuale: number | null;
  prezzo_al: string | null;
  valore: number | null;
  non_realizzato: number | null;
}

export interface BrokerImport {
  formato: string;
  operazioni: number;
  scartate: { riga: number | null; motivo: string }[];
  posizioni: BrokerPosition[];
  non_riconosciute: string[];
  specifica: Record<string, unknown> | null;
  nota: string;
}

export interface WhatIfSide {
  id: string;
  dal: string;
  al: string;
  anni: number;
  investito: number;
  valore_lordo: number;
  commissioni: number;
  bollo: number;
  plusvalenza: number;
  imposte: number;
  netto: number;
  guadagno_netto: number;
  rendimento_annuo_lordo: number;
  rendimento_annuo_netto: number;
  perdita_massima: number;
  minusvalenza_compensabile: number;
  percorso: { data: string; valore: number }[];
}

export interface BondCalc {
  anni_alla_scadenza: number;
  cedola_precedente: string;
  cedola_successiva: string;
  cedole_rimanenti: number;
  rateo: number;
  prezzo_tel_quel: number;
  rendimento_lordo: number;
  rendimento_lordo_annuo_effettivo: number;
  rendimento_netto: number;
  rendimento_netto_dopo_bollo: number;
  duration_macaulay: number;
  duration_modificata: number;
  convessita: number;
  tassi: Record<string, { prezzo: number; variazione: number }>;
  minusvalenza_a_scadenza: number;
  aliquota: number;
  conto_deposito?: { lordo: number; netto_dopo_bollo: number; differenza_titolo_meno_deposito: number };
  curva_aaa: { del: string | null; tasso_stessa_scadenza: number; spread_stimato: number; punti: Record<string, number> } | null;
  versione_modello: string;
  avvertenza: string;
}

export interface AnalogRow {
  id: string;
  dal: string;
  al: string;
  correlazione: number;
  rendimento_dopo: number;
  percorso: number[];
}

export interface Analogs {
  titolo: string;
  dal: string;
  al: string;
  finestra_mesi: number;
  orizzonte_mesi: number;
  percorso: number[];
  analoghi: AnalogRow[];
  finestre_esaminate: number;
  titoli_esaminati: number;
  confronto: {
    valutabile: boolean;
    motivo?: string;
    media_analoghi?: number;
    media_base?: number;
    mediana_analoghi?: number;
    quota_positivi_analoghi?: number;
    quota_positivi_base?: number;
    p_mann_whitney?: number;
    p_a_caso?: number;
    finestre_base?: number;
  };
  nota: string;
}

export interface ScreenQuestion {
  specifica: Record<string, unknown>;
  filtri_leggibili: string[];
  spiegazione: string;
  non_tradotto: string;
  riusato: boolean;
  costo_usd: number;
  nota: string;
}

export interface QuarterReport {
  periodo: { dal: string; al: string; tipo: string };
  anno_prima: { dal: string; al: string } | null;
  valuta: string;
  voci: { voce: string; ora: string | null; anno_prima: string | null; variazione: string | null }[];
  depositi: string[];
  avvisi: string[];
  nota: string;
}

export interface QuarterReportText {
  testo: { sintesi: string; positivi: string[]; negativi: string[] } | null;
  riusato: boolean;
  costo_usd: number;
  nota?: string | null;
}

export interface IndexMembers {
  indice: string;
  al: string;
  file_aggiornato_al: string | null;
  membri: { ticker: string; id: string; nome: string | null; dal: string; anni: number; in_watchlist: boolean; pagina: boolean }[];
  numero: number;
  cambi: { data: string; ticker: string; evento: "ingresso" | "uscita" }[];
  anni_cambi: number;
  ricambio: { anni: number; membri_allora: number; ancora_dentro: number; quota: number | null };
  fonte: string;
}

export interface ShortRow {
  data: string;
  shares: number;
  shares_prior?: number;
  days?: number;
  pct_float?: number;
  pct_outstanding?: number;
}

export interface ShortInterest {
  livello: "alto" | "medio" | "basso" | "non disponibile";
  ultima: ShortRow | null;
  variazione: number | null;
  storico: ShortRow[];
  vecchio: boolean;
  nota: string;
}

export interface LookThroughShare {
  nome: string;
  valore: number;
  peso: number;
}

export interface LookThrough {
  totale: number;
  titoli: {
    ticker: string;
    nome: string;
    valore: number;
    peso: number;
    via: string[];
  }[];
  numero_titoli: number;
  primi_10: number;
  concentrazione_hhi: number;
  titoli_equivalenti: number | null;
  settori: LookThroughShare[];
  paesi: LookThroughShare[];
  non_attribuito: number;
  sovrapposizioni: {
    a: string;
    b: string;
    titoli_comuni: number;
    sovrapposizione: number;
  }[];
  file: {
    id: string;
    formato: string;
    righe: number;
    somma_pesi: number;
    scartate: string[];
  }[];
  nota: string;
  versione_modello: string;
}

export interface LookThroughInput {
  id: string;
  valore: number;
  composizione_csv?: string | null;
}

export interface WhatIf {
  as_of: string;
  nota: string;
  avvisi: string[];
  titolo: WhatIfSide | null;
  riferimento: WhatIfSide | null;
}

export interface EarningsQualityYear {
  esercizio: string;
  piotroski: {
    punteggio: number;
    calcolabili: number;
    parziale: boolean;
    segnali: { chiave: string; nome: string; ok: boolean | null }[];
  };
  sloan: number | null;
  beneish: {
    m_score: number | null;
    indici: Record<string, number | null>;
    mancano: string[];
    sopra_soglia: boolean | null;
  };
}

export interface EarningsQuality {
  instrument: string;
  as_of: string;
  anni: EarningsQualityYear[];
  ultimo: EarningsQualityYear | null;
  valuta: string | null;
  soglie: { piotroski_solido: number; piotroski_debole: number; sloan_alto: number; beneish: number };
  nota: string;
}

export interface SeasonalityMonth {
  mese: number;
  nome: string;
  anni: number;
  media: number | null;
  mediana: number | null;
  quota_positivi: number | null;
  p: number | null;
  p_corretto: number | null;
  significativo: boolean;
}

export interface Seasonality {
  instrument: string;
  dal: string | null;
  mesi_osservati: number;
  anni: number;
  per_mese: SeasonalityMonth[];
  sell_in_may: {
    anni: { anno: number; maggio_ottobre: number; novembre_aprile: number }[];
    media_maggio_ottobre: number | null;
    media_novembre_aprile: number | null;
    p: number | null;
    significativo: boolean;
  };
  verdetto: string;
  avvisi: string[];
  nota: string;
}

export interface InsiderSide {
  operazioni: number;
  insider: number;
  azioni: number;
  controvalore: number;
  senza_prezzo: number;
}

export interface InsiderData {
  instrument: string;
  dal: string;
  mesi: number;
  acquisti: InsiderSide;
  vendite: InsiderSide;
  saldo_controvalore: number;
  altre_operazioni: Record<string, number>;
  grappoli: { dal: string; al: string; insider: string[] }[];
  verdetto: string;
  ultime: {
    data: string;
    depositato: string;
    code: string;
    acquired: boolean;
    owner_name: string;
    relationship: string;
    title: string;
    shares: number | null;
    price: number | null;
    controvalore: number | null;
    owned_after: number | null;
    direct: boolean;
    form: string;
  }[];
  trimestri_letti: string[];
  nota: string;
}

export interface ChartNote {
  id: string;
  data: string;
  prezzo: number | null;
  testo: string;
  creata: string;
}

export interface LabelGroup {
  nome: string;
  conteggio: number;
  strumenti: string[];
}

export interface SearchHit extends GeneralItem {
  punteggio: number;
}

export interface Prices {
  instrument: string;
  source: string | null;
  currency: string | null;
  adjustment: string | null;
  available_sources: string[];
  split_applied: { data: string; rapporto: number }[];
  warnings: string[];
  dates: string[];
  close: number[];
  last_date: string | null;
}

/** Prezzi scaricati al momento da Yahoo e non salvati (ADR 0136). Orari in UTC; con "max" una
 * chiusura al giorno, alle 12:00 della sua data. */
export interface Intraday {
  instrument: string;
  range: "1g" | "1s" | "max";
  source: string;
  currency: string;
  interval: string;
  exchange_timezone: string;
  times: string[];
  close: number[];
  discarded: number;
  retrieved_at: string;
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

export interface StabilityRow {
  indice: string;
  anni: number;
  dal: string | null;
  al: string | null;
  mediana: number | null;
  scarto_tipo: number | null;
  minimo: number | null;
  massimo: number | null;
  anni_negativi: number;
  tendenza_annua: number | null;
  giudizio: "stabile" | "variabile" | "instabile" | "pochi_anni";
  motivo: string;
}

export interface DebtSchedule {
  livello: "basso" | "medio" | "alto" | "non_valutabile";
  motivo?: string;
  regole: string;
  esercizio?: string;
  valuta?: string;
  scadenze?: { quando: string; importo: number | null }[];
  totale?: number;
  prossimi_due_anni?: number;
  cassa?: number | null;
  flusso_libero?: number | null;
  anni_di_flusso_per_due_anni?: number | null;
  muri?: string[];
  costo_medio_debito?: number | null;
  note?: string[];
}

export interface Allocation {
  voto: string;
  motivo?: string;
  voti?: Record<string, string>;
  regole: Record<string, string>;
  dal?: string;
  al?: string;
  esercizi?: number;
  valuta?: string | null;
  flusso_operativo?: number | null;
  flusso_libero?: number | null;
  impieghi?: Record<string, number | null>;
  quote?: Record<string, number | null>;
  debito_variazione?: number | null;
  cassa_variazione?: number | null;
  stock_option?: number | null;
  rendimento_capitale_aggiunto?: number | null;
  nota_rendimento?: string | null;
  azioni_variazione_annua?: number | null;
  distribuito_su_flusso_libero?: number | null;
}

export interface Fundamentals {
  avvertenza: string;
  bilanci: { currency: string | null; years: { fiscal_year_end: string }[]; warnings: string[] };
  indici: Ratio[];
  // scadenze del debito (ADR 0071)
  scadenze_debito?: DebtSchedule;
  // pagella dell'allocazione del capitale (ADR 0070)
  allocazione?: Allocation;
  // stabilita' della redditivita' (ADR 0068)
  stabilita?: { giudizio: string; guida: string | null; indici: StabilityRow[]; regole: string };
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
  spent_by_kind_usd?: Record<string, number>;
  model_routine?: string;
  model_deep?: string;
  weekly_comments?: boolean;
  key_expires?: string | null;
  key_days_left?: number | null;
}

// --- AI per le decisioni (Fase 5.5) ----------------------------------------------------

export interface AiValidation {
  final: { violations: Violation[]; statements_checked: number; numbers_checked: number } | null;
  first: { violations: Violation[]; statements_checked: number; numbers_checked: number } | null;
  attempts: number;
  error: string | null;
  stop_reason: string | null;
  confidence_ceiling: string;
  confidence_reasons: string[];
  action_capped?: string | null;
}

export type AiTextOutput = Record<string, Affermazione[] | Affermazione | string>;

export interface AiComment {
  id: number;
  tipo: "commento" | "avvocato" | "prova";
  titolo: string;
  creato: string;
  dati_del: string | null;
  modello: string;
  modo: "subito" | "blocco";
  stato: "validated" | "partial" | "refused" | "error";
  output: AiTextOutput | null;
  validazione: AiValidation;
  evidenze: Evidence[];
  token: { ingresso: number; uscita: number; cache_letti: number; cache_scritti: number };
  costo_usd: number;
  precedente: number | null;
  riusato?: boolean;
}

export interface InstrumentAi {
  commento: AiComment | null;
  commento_aggiornato: boolean | null;
  avvocato: AiComment | null;
}

export interface TrialText {
  etichetta: string;
  id: number;
  stato: AiComment["stato"];
  output: AiTextOutput | null;
  voto: number | null;
  nota: string;
  modello?: string;
  costo_usd?: number;
}

export interface TrialModel {
  modello: string;
  id_modello: string;
  testi: number;
  voto_medio: number | null;
  frasi_controllate: number;
  frasi_tolte: number;
  quota_tolta: number | null;
  errori_di_natura: number;
  falliti: number;
  token_ingresso_medi: number;
  token_uscita_medi: number;
  token_da_cache: number;
  costo_totale_usd: number;
  costo_medio_usd: number;
  stima_mese_per_titolo_usd: number;
}

export interface Trial {
  prova: number | null;
  creata?: string;
  completa?: boolean;
  visibile?: boolean;
  titoli?: { titolo: string; testi: TrialText[]; evidenze: Evidence[] }[];
  modelli?: TrialModel[];
  in_corso: boolean;
  errore: string | null;
}

// --- Backtest (Fase 3.4) ---------------------------------------------------------------

export type ReturnStats = Statistics["statistiche"];

export interface RunSummary {
  params: Record<string, number>;
  start: string;
  end: string;
  annual_return: number | null;
  annual_volatility: number | null;
  sharpe_annual: number | null;
  max_drawdown: number | null;
  turnover_annual: number;
  costs_eur: number;
  taxes_eur: number;
  final_value_eur: number;
  rebalances: number;
}

export interface BacktestPeriod {
  summary: RunSummary;
  stats: ReturnStats | null;
  stats_reason: string | null;
  nav: [string, number][];
  benchmark: RunSummary | null;
  benchmark_nav: [string, number][];
}

export interface Backtest {
  calc_run_id: number;
  name: string;
  strategy: string;
  as_of: string;
  universo: string[];
  configs: RunSummary[];
  final_params: Record<string, number>;
  development: BacktestPeriod;
  walk_forward: {
    train_start: string;
    train_end: string;
    test_start: string;
    test_end: string;
    chosen: Record<string, number>;
    train_sharpe_annual: number;
    test_return: number;
  }[];
  walk_forward_oos: BacktestPeriod | null;
  deflated: {
    sharpe_annual: number;
    trials: number;
    trials_in_this_run: number;
    threshold_annual: number;
    probability: number;
    probabilistic_vs_zero: number;
    observations: number;
  };
  pbo: { probability: number; splits: number; blocks: number; median_logit: number; oos_loss_probability: number } | null;
  pbo_reason: string | null;
  vault_start: string | null;
  vault_end: string | null;
  vault: BacktestPeriod | null;
  cassaforte: { dal: string | null; al: string | null; aperta: boolean; aperture_precedenti: { calc_run: number; il: string }[] };
  exit_sensitivity: Record<string, number | null>;
  coverage: {
    avg_universe: number;
    avg_selected: number;
    deduced_share: number;
    instruments_without_listing: string[];
    listing_events_official: number;
    listing_events_deduced: number;
    exits: { titolo: string; data_uscita: string; liquidato_il: string; rendimento_uscita: number }[];
    unfilled_orders: number;
    executed_at_close: number;
    stale_fx_days: number;
  };
  fonti: Record<string, { fonte: string; rettifica: string; quota_giorni_fonte_singola: number; note: string[] }>;
  avvisi: string[];
  avvertenza: string;
  specifica?: Record<string, unknown>;
}

export interface BacktestListItem {
  id: number;
  nome: string;
  strategia: string;
  eseguito_il: string;
  as_of: string;
  configurazioni: number;
  cassaforte_aperta: boolean;
  sharpe_sviluppo: number | null;
  sharpe_deflazionato: number | null;
}

export interface StrategyInfo {
  nome: string;
  descrizione: string;
  parametri: Record<string, { predefinito: number; minimo: number; massimo: number; intero: boolean; descrizione: string }>;
}

// --- Screener (Fase 3.5) -----------------------------------------------------------------

export interface ScreenRow {
  id: string;
  sector: string | null;
  state: "passa" | "non_passa" | "non_valutabile";
  failed: string[];
  missing: string[];
  confidence: number;
  confidence_reasons: string[];
  scores: Record<string, number | null>;
  composite: number | null;
  compared_with: string;
  values: Record<string, number | null>;
  rank: number | null;
  warnings: string[];
}

export interface Screen {
  calc_run_id: number;
  name: string;
  as_of: string;
  weights: Record<string, number>;
  filters: string[];
  passed: ScreenRow[];
  not_evaluable: ScreenRow[];
  failed: ScreenRow[];
  truncated: number;
  universo: string[];
  avvisi: string[];
  avvertenza: string;
}

export interface ScreenField {
  campo: string;
  tipo: string;
  gruppo: string;
  descrizione: string;
}

// --- Portafogli (Fase 4.1) ----------------------------------------------------------------

export interface Holding {
  instrument: string;
  currency: string;
  target_weight: number;
  weight: number;
  value_eur: number;
  value_local: number;
  price: number | null;
  price_date: string | null;
  quantity: number | null;
  eur_per_unit: number;
  cost_basis_eur: number;
  unrealized_eur: number;
  quality: number | null;
  quality_reasons: string[];
  below_threshold: boolean;
  sector: string | null;
  country?: string | null;
  source: string | null;
}

export interface RiskMeasure {
  method: "storico" | "normale" | "ewma";
  var: number;
  es: number;
  var_eur: number;
  es_eur: number;
}

export interface RiskReport {
  level: number;
  start: string;
  end: string;
  observations: number;
  nav_eur: number;
  volatility_annual: number;
  measures: RiskMeasure[];
  worst_day: [string, number];
  contributions: { instrument: string; weight: number; volatility_annual: number; contribution: number }[];
  backtest: {
    window: number;
    days: number;
    exceedances: number;
    expected: number;
    kupiec_lr: number;
    kupiec_p: number;
    independence_lr: number;
    independence_p: number;
    conditional_lr: number;
    conditional_p: number;
    verdict: string;
    series: [string, number, number][];
  } | null;
  backtest_reason: string | null;
  notes: string[];
}

export interface StressImpact {
  instrument: string;
  weight: number;
  move: number | null;
  contribution: number;
  sensitivity: number | null;
  std_error: number | null;
}

export interface StressScenario {
  kind: "storico" | "mercato" | "cambio" | "tassi";
  name: string;
  assumption: string;
  start: string | null;
  end: string | null;
  impact: number | null;
  impact_eur: number | null;
  coverage: number | null;
  benchmark_move: number | null;
  rows: StressImpact[];
  reason: string | null;
  notes: string[];
}

export interface FactorCoefficient {
  name: string;
  value: number;
  std_error: number;
  t_stat: number;
  p_value: number;
}

export interface StressReport {
  end: string;
  nav_eur: number;
  scenarios: StressScenario[];
  concentration: {
    positions: number;
    herfindahl: number;
    effective_positions: number;
    largest: [string, number];
    top3_share: number;
    over_limit: [string, number][];
  };
  factors: {
    region: string;
    start: string;
    end: string;
    regression: {
      model: string;
      months: number;
      alpha_monthly: FactorCoefficient;
      alpha_annual: number;
      betas: FactorCoefficient[];
      r_squared: number;
      adj_r_squared: number;
      newey_west_lags: number;
      warnings: string[];
    };
  } | null;
  factors_reason: string | null;
  notes: string[];
}

export interface ConstructionProposal {
  method: string;
  label: string;
  weights: {
    instrument: string;
    sector: string | null;
    weight: number;
    low: number | null;
    high: number | null;
    current: number;
    risk_share: number;
  }[];
  cash: number;
  volatility_annual: number;
  var: number;
  es: number;
  effective_positions: number;
  top_risk: [string, number];
  turnover: number | null;
  trading_cost_eur: number | null;
  tax_eur: number | null;
  expected_return: number | null;
  sharpe: number | null;
}

export interface ConstructionReport {
  start: string;
  end: string;
  observations: number;
  shrinkage: number;
  level: number;
  title_limit: number;
  sector_limit: number;
  samples: number;
  proposals: ConstructionProposal[];
  failures: Record<string, string>;
  notes: string[];
}

export interface SegmentEffect {
  segment: string;
  portfolio_weight: number;
  benchmark_weight: number;
  portfolio_return: number | null;
  benchmark_return: number | null;
  allocation: number;
  selection: number;
  interaction: number;
}

export interface AttributionReport {
  performance: {
    twr_total: number;
    twr_annual: number | null;
    mwr_annual: number | null;
    benchmark_twr_total: number | null;
    benchmark_twr_annual: number | null;
    flows: [string, number][];
    years: number;
  };
  brinson: {
    by: string;
    portfolio_return: number;
    benchmark_return: number;
    allocation: number;
    selection: number;
    interaction: number;
    other: number;
    segments: SegmentEffect[];
  } | null;
  brinson_reason: string | null;
  fx: { total: number; by_currency: Record<string, number>; benchmark_total: number | null };
  factors: {
    exposure: NonNullable<StressReport["factors"]>;
    risk_free_annual: number;
    contributions: { factor: string; beta: number; t_stat: number; premium_annual: number; contribution_annual: number }[];
    alpha_annual: number;
  } | null;
  factors_reason: string | null;
  notes: string[];
}

export interface Portfolio {
  calc_run_id: number;
  name: string;
  mode: "pesi" | "quantita";
  start: string;
  end: string;
  as_of: string;
  initial_capital_eur: number;
  summary: RunSummary;
  stats: ReturnStats | null;
  stats_reason: string | null;
  nav: [string, number][];
  benchmark: RunSummary | null;
  benchmark_nav: [string, number][];
  excess_return_annual: number | null;
  holdings: Holding[];
  cash_eur: number;
  cash_weight: number;
  confidence: number | null;
  commission_eur: number;
  spread_eur: number;
  ftt_eur: number;
  taxes_eur: number;
  dividends_eur: number;
  rebalances: { day: string; turnover: number; selected: number; capped: number }[];
  skipped_within_band: number;
  exits: Record<string, unknown>[];
  exposures: { settore: Record<string, number>; valuta: Record<string, number>; paese?: Record<string, number> };
  risk: RiskReport | null;
  risk_reason: string | null;
  // assenti nei portafogli calcolati prima della Fase 4.3
  stress?: StressReport | null;
  stress_reason?: string | null;
  costruzione?: ConstructionReport | null;
  costruzione_reason?: string | null;
  // assente nei portafogli calcolati prima della Fase 4.5
  attribuzione?: AttributionReport | null;
  attribuzione_reason?: string | null;
  avvisi: string[];
  avvertenza: string;
  specifica?: unknown;
}

export interface PortfolioListItem {
  id: number;
  nome: string | null;
  eseguito_il: string;
  as_of: string | null;
  dal: string | null;
  al: string | null;
  valore_finale_eur: number | null;
  rendimento_annuo: number | null;
  confidenza: number | null;
  var_storico: number | null;
}

// --- stime degli analisti (ADR 0040): stima di terzi, non verificata ---
export interface EstimateStats {
  avg?: number;
  low?: number;
  high?: number;
  analisti?: number;
  valuta?: string;
}
export interface AnalystEstimates {
  titolo: string;
  fonte: string;
  natura: string;
  aggiornato_al: string | null;
  periodi: { periodo: "trimestre" | "esercizio"; inizio: string | null; fine: string; eps: EstimateStats; ricavi: EstimateStats }[];
  prezzo_obiettivo: { mean?: number; median?: number; low?: number; high?: number; valuta?: string; data: string } | null;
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

// --- schede decisionali (Fase 5.1, ADR 0025) ---

export interface ValueRange {
  bear: number;
  base: number;
  bull: number;
}

export interface Pillar {
  score: number | null;
  level: string | null;
  reason: string | null;
}

export interface DecisionCard {
  id: string;
  sector: string | null;
  currency: string;
  price: number;
  price_date: string;
  method: "dcf" | "multipli" | null;
  values: ValueRange | null;
  other_method_base: number | null;
  methods_gap: number | null;
  method_notes: string[];
  quality: Pillar;
  price_pillar: Pillar;
  risk: Pillar;
  context: Pillar;
  margin_of_safety: number | null;
  margin_reasons: string[];
  entry_price: number | null;
  distance_to_entry: number | null;
  upside_to_base: number | null;
  zone: string | null;
  zone_label: string | null;
  judgment: string;
  confidence: number;
  confidence_level: string;
  confidence_reasons: string[];
  compared_with: string;
  facts: Record<string, number | null>;
  reasons: string[];
  avvisi: string[];
  valuta_quotazione: string;
  prezzo_quotazione: number | null;
  ingresso_quotazione: number | null;
  valutazione_calc_run_id: number | null;
  piano?: BuyPlan;
  snapshot_id?: number;
  as_of?: string;
}

export interface Decisions {
  as_of: string | null;
  avvertenza: string;
  schede: DecisionCard[];
  ultimo_calcolo?: string | null;
  calc_run_id?: number;
  schede_salvate?: number;
}

export interface DecisionPoint {
  as_of: string;
  prezzo: number;
  valuta: string;
  bear: number | null;
  base: number | null;
  bull: number | null;
  ingresso: number | null;
  metodo: string | null;
  giudizio: string;
  zona: string | null;
  confidenza: number;
}

export interface ValueChange {
  dal: string;
  al: string;
  valore_prima: number;
  valore_dopo: number;
  prezzo_prima: number;
  prezzo_dopo: number;
  contributi?: { step: string; label: string; change: number }[];
  motivo?: string;
}

export interface DecisionHistory {
  titolo: string;
  punti: DecisionPoint[];
  cambiamenti_valore: ValueChange[];
}

// --- portafoglio simulato e diario (Fase 5.4, ADR 0028) ---

export interface PaperTrade {
  order_id: number;
  instrument: string;
  side: "compra" | "vendi" | "annulla";
  decided: string;
  status: "eseguito" | "in_attesa" | "annullato" | "non_eseguito";
  executed: string | null;
  price: number | null;
  amount_eur: number | null;
  costs_eur: number | null;
  realized_eur: number | null;
  note: string;
  nota_ordine: string;
}

export interface PaperPosition {
  instrument: string;
  currency: string;
  units: number;
  shares: number;
  price: number;
  value_eur: number;
  weight: number;
  cost_eur: number;
  unrealized_eur: number;
}

export interface Paper {
  as_of: string;
  start: string | null;
  end: string;
  capital: number;
  cash: number;
  nav: number;
  total_return: number | null;
  benchmark_return: number | null;
  max_drawdown: number | null;
  costs_eur: number;
  realized_eur: number;
  positions: PaperPosition[];
  trades: PaperTrade[];
  curve: { day: string; nav: number; benchmark: number | null }[];
  notes: string[];
  benchmark_pesi: Record<string, number>;
  rischio: { var: number; es: number; days: number; level: number } | null;
  soglia_var: number;
  settori: Record<string, number>;
  avvertenza: string;
}

export interface JournalReview {
  months: number;
  due: string;
  reached: boolean;
  stock_return: number | null;
  benchmark_return: number | null;
  excess: number | null;
  outcome: string | null;
  outcome_label: string | null;
  nota: string | null;
  da_rivedere: boolean;
}

export interface JournalDecision {
  id: number;
  creata: string;
  giorno: string;
  titolo: string;
  azione: string;
  azione_testo: string;
  prezzo: number | null;
  valuta: string | null;
  checklist_id: number | null;
  ordine_simulato: number | null;
  tesi: string;
  uscita: string;
  nota: string;
  correzioni: { il: string; tesi: string; uscita: string; nota: string }[];
  revisioni: JournalReview[];
  condizioni: ThesisResult[];
}

// --- tesi rotta (ADR 0053) ---
export interface ThesisCondition {
  metric: string;
  op: "min" | "max";
  threshold: number; // percentuali come frazioni: 0.20 = 20%
}

export interface ThesisResult extends ThesisCondition {
  text: string;
  value: number | null;
  status: "regge" | "rotta" | "non_misurabile";
}

export type ThesisMetrics = Record<string, { etichetta: string; percentuale: boolean }>;

export interface Journal {
  as_of: string;
  decisioni: JournalDecision[];
  da_rivedere: { id: number; titolo: string; mesi: number }[];
  benchmark_pesi: Record<string, number>;
  metriche_tesi: ThesisMetrics;
  in_attesa?: JournalWait[];
  avvertenza: string;
}

// --- periodo di riflessione (ADR 0060) ---
// --- revisione di fine anno (ADR 0065) ---
export interface YearEndReview {
  anno: number;
  dicembre: boolean;
  voci: { chiave: string; titolo: string; stato: "da_fare" | "ok" | "info"; dettaglio: string; pagina: string }[];
  da_fare: number;
  avvertenza: string;
}

// --- fondo di emergenza (ADR 0064) ---
export interface EmergencyRequest {
  spese_mensili_eur: number;
  lavoro: string;
  un_solo_reddito: boolean;
  persone_a_carico: number;
  casa_di_proprieta: boolean;
  auto: boolean;
  liquidita_eur: number;
  risparmio_mensile_eur: number;
  correzione_mesi: number;
}

export interface EmergencyPlan {
  months: number;
  reasons: string[];
  target_eur: number;
  liquid_eur: number;
  gap_eur: number;
  investable_eur: number;
  months_to_fill: number | null;
  liquidita: { rendimento_annuo: number; del: string; interessi_annui_eur: number } | null;
  lavori: Record<string, string>;
  avvertenza: string;
}

// --- scenario a parole (ADR 0063) ---
export interface ScenarioShocks {
  mercato_pct: number | null;
  tassi_pb: number | null;
  petrolio_pct: number | null;
  dollaro_pct: number | null;
}

export interface ScenarioImpact {
  shock: ScenarioShocks;
  limiti: string[];
  titoli: {
    instrument: string;
    move: number | null;
    band: number | null;
    weight: number | null;
    used: string[];
    missing: string[];
    weak: string[];
  }[];
  portafoglio: { movimento: number | null; banda: number | null; coperto: number; valore_eur: number | null };
  benchmark_mercato: Record<string, number> | null;
  note: string[];
  avvertenza: string;
}

export interface ScenarioAnswer {
  id: number;
  testo: string;
  riusato: boolean;
  stato: string;
  modello: string;
  costo_usd: number;
  traduzione:
    | (ScenarioShocks & { titolo: string; ipotesi: string[]; non_traducibile: string[] })
    | null;
  nota: string | null;
  impatto?: ScenarioImpact;
}

export interface ScenarioHistoryItem {
  id: number;
  creato: string;
  testo: string;
  stato: string;
  traduzione: (ScenarioShocks & { titolo: string }) | null;
}

// --- sensibilita' a tassi, petrolio e dollaro (ADR 0062) ---
export interface SensitivityItem {
  factor: "mercato" | "tassi" | "petrolio" | "dollaro";
  beta: number;
  std_error: number;
  t: number;
  reliable: boolean;
  shock: number;
  move: number;
}

export interface SensitivityData {
  titoli: { instrument: string; weeks: number; r2: number | null; items: SensitivityItem[]; missing: string[]; reason: string | null }[];
  shock: Record<string, number>;
  etichette: Record<string, string>;
  benchmark: Record<string, number> | null;
  tassi: Record<string, string>;
  note: string[];
  avvertenza: string;
}

// --- concorrenti automatici (ADR 0073) ---
export interface PeersData {
  instrument: string;
  scelti_a_mano: string[];
  settore?: { sic: string; descrizione: string };
  candidati?: number;
  concorrenti: {
    id: string;
    nome: string;
    sic: string;
    cifre_in_comune: number;
    ricavi_rispetto: number | null;
    perche: string;
    in_watchlist: boolean;
  }[];
  motivo?: string;
  nota: string;
}

// --- nuovi rischi nel 10-K (ADR 0072) ---
export interface RisksData {
  instrument: string;
  stato: "ok" | "non_valutabile";
  motivo?: string;
  nota: string;
  dopo?: { deposito: string; esercizio: string | null; parole: number };
  prima?: { deposito: string; esercizio: string | null; parole: number };
  paragrafi_dopo?: number;
  nuovi?: { n: number; testo: string }[];
  quanti_nuovi?: number;
  quanti_rimossi?: number;
  rimossi?: string[];
  riassunto?: {
    sintesi: string;
    nuovi: { titolo: string; spiegazione: string; paragrafi: number[] }[];
  } | null;
  riassunto_modello?: string | null;
}

// --- crescita per segmento (ADR 0069) ---
export interface SegmentMember {
  membro: string;
  nome: string;
  ricavi: Record<string, number>;
  utile_operativo: Record<string, number>;
  ultimo: number | null;
  peso: number | null;
  crescita_ultimo_anno: number | null;
  crescita_media_annua: number | null;
  anni_media: number | null;
  margine_operativo: number | null;
}

export interface SegmentAxis {
  asse: string;
  nome: string;
  valuta: string;
  esercizi: string[];
  totale_membri: Record<string, number>;
  membri: SegmentMember[];
  piu_veloce: string | null;
  in_calo: string[];
}

export interface PayYear {
  anno: string;
  peo_totale: number | null;
  peo_pagato: number | null;
  pagato_su_totale: number | null;
  altri_totale: number | null;
  altri_pagato: number | null;
  tsr: number | null;
  rendimento_anno: number | null;
  rendimento_concorrenti_anno: number | null;
  utile_netto: number | null;
  misura_scelta: number | null;
  stesso_verso: boolean | null;
}

/** Compensi contro risultati dalle deleghe SEC (ADR 0074). */
export interface PayData {
  instrument: string;
  nota: string;
  regole?: string;
  anni: PayYear[];
  motivo?: string;
  giudizio?: "allineati" | "misti" | "disallineati" | "non_valutabile";
  anni_confrontati?: number;
  anni_stesso_verso?: number;
  tsr_finale?: number | null;
  tsr_concorrenti_finale?: number | null;
  batte_concorrenti?: boolean | null;
  pagato_su_totale_cumulato?: number | null;
  attenzione?: boolean;
}

export interface SegmentsData {
  instrument: string;
  assi: SegmentAxis[];
  motivo?: string;
  nota: string;
}

// --- campanelli d'allarme nei depositi SEC (ADR 0067) ---
export interface RedFlag {
  data: string;
  codice: string;
  gravita: "grave" | "attenzione";
  voce: string;
  perche: string;
  url: string;
  deposito: string;
}

export interface RedFlagsData {
  instrument: string;
  anni: number;
  depositi_letti: number;
  livello: "rosso" | "giallo" | "verde" | "non_valutabile";
  dal?: string;
  motivo?: string;
  campanelli: RedFlag[];
  regole: { codice: string; gravita: string; voce: string; perche: string }[];
  nota: string;
}

// --- liquidita' del titolo (ADR 0061) ---
export interface LiquidityData {
  titolo: string;
  fonte: string;
  valuta: string;
  origine_posizione: string;
  partecipazione: number;
  sessions: number;
  sessions_with_volume: number;
  zero_volume_share: number;
  adv_local: number | null;
  adv_eur: number | null;
  volume_median: number | null;
  spread: number | null;
  spread_pairs: number;
  position_eur: number | null;
  days_to_sell: number | null;
  level: "alta" | "media" | "bassa" | "non_misurabile";
  notes: string[];
  nota: string;
}

export interface JournalWait {
  id: number;
  titolo: string;
  creata: string;
  prezzo: number | null;
  valuta: string | null;
  tesi: string;
  motivi: string[];
  ordine_simulato_eur: number | null;
  esito: "aperta" | "confermata" | "annullata";
  decisione: number | null;
  pronto_dal: string;
  pronto: boolean;
  ore_mancanti: number;
}

// --- errori ricorrenti dal diario (ADR 0054) ---
export interface JournalPattern {
  key: string;
  label: string;
  found: boolean;
  cases: number;
  out_of: number;
  examples: number[];
  text: string;
  hint: string;
}

export interface JournalPatterns {
  as_of: string;
  decisioni: number;
  abitudini: JournalPattern[];
  trovate: string[];
  nota: string;
  avvertenza: string;
}

// --- consumo AI (ADR 0056) ---
export interface AiUsageBucket {
  key: string;
  label: string;
  calls: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  batch_calls: number;
  cost_usd: number;
  cost_per_call_usd: number | null;
  cache_share: number | null;
  batch_share: number | null;
}

export interface AiMonthlyReview {
  month: string;
  budget_usd: number;
  total_usd: number;
  prev_total_usd: number;
  calls: number;
  share: number | null;
  cache_share: number | null;
  batch_share: number | null;
  lines: {
    key: string;
    label: string;
    calls: number;
    cost_usd: number;
    cost_per_call_usd: number | null;
    prev_cost_usd: number;
    change: number | null;
  }[];
  advice: string[];
}

export interface AiPairStats {
  model: string;
  prompt_version: string;
  texts: number;
  production_texts: number;
  failed_share: number;
  removed_share: number | null;
  avg_score: number | null;
  rated: number;
}

export interface AiQuality {
  lavori: {
    lavoro: string;
    nome: string;
    modello: string;
    versione: string;
    esito: "approvato" | "bocciato" | "da_provare" | "primo";
    motivi: string[];
    in_uso: AiPairStats | null;
    riferimento: AiPairStats | null;
  }[];
  commenti_modello: string;
  commenti_nota: string;
}

export interface AiUsage {
  as_of: string;
  limite: {
    budget_usd: number;
    spent_usd: number;
    share: number | null;
    projected_usd: number;
    projected_share: number | null;
    level: "ok" | "attenzione" | "superato";
    days_elapsed: number;
    days_in_month: number;
  };
  mese: { totale: AiUsageBucket; per_funzione: AiUsageBucket[]; per_modello: AiUsageBucket[] };
  per_mese: AiUsageBucket[];
  modelli: { abituale: string; approfondito: string; notizie: string; report?: string };
  riduzione?: {
    soglia: number;
    spenta: boolean;
    attiva: boolean;
    da_usd: number | null;
    modelli: { lavoro: string; normale: string; ora: string }[];
  };
  mese_scorso?: AiMonthlyReview;
  qualita?: AiQuality;
  soglia_avviso: number;
  regole: string[];
}

export interface JournalRequest {
  titolo: string;
  azione: string;
  tesi: string;
  uscita: string;
  nota: string;
  checklist_id?: number | null;
  ordine_simulato_eur?: number | null;
  vendi_simulato?: boolean;
  condizioni?: ThesisCondition[] | null;
}

// --- avvisi (Fase 5.3, ADR 0027) ---

export interface AlertEntry {
  id: number;
  creato: string;
  tipo: string;
  titolo: string;
  testo: string;
  inviato: boolean;
  nota: string;
}

export interface Alerts {
  giorni: number;
  avvisi: AlertEntry[];
}

// --- watchlist operativa (Fase 5.2, ADR 0026) ---

export interface Sizing {
  plausible_drop: number;
  drop_source: string;
  risk_weight: number;
  weight: number;
  amount_eur: number;
  risk_amount_eur: number;
  price_eur: number | null;
  shares: number | null;
  limited_by: string[];
  notes: string[];
}

export interface SizingRules {
  capital_eur: number;
  risk_per_position: number;
  max_stock: number;
  max_sector: number;
}

export interface Tranche {
  n: number;
  top: number;
  bottom: number | null;
  share: number;
  amount_eur: number | null;
  reached: boolean;
  below_bear: boolean;
}

export type PlanAction = "compra" | "verifica" | "non_comprare" | "vendi" | "non_valutabile";

export interface BuyPlan {
  action: PlanAction;
  label: string;
  reasons: string[];
  entry: number | null;
  currency: string;
  tranches: Tranche[];
  reached_share: number;
  reached_eur: number | null;
  position_eur: number | null;
  step: number | null;
  step_source: string | null;
  shares_rule: string | null;
  wait_until: string | null;
  version: string;
}

export interface CalibrationOutcome {
  n: number;
  n_with_outcome: number;
  mean_return: number | null;
  median_return: number | null;
  mean_excess: number | null;
  hit_rate: number | null;
}

export interface CalibrationSummary {
  start: string | null;
  end: string | null;
  months: number;
  observations: number;
  evaluable: number;
  by_action: Record<string, number>;
  by_year: Record<string, Record<string, number>>;
  by_instrument: Record<string, Record<string, number | null>>;
  distance_quantiles: Record<string, number | null>;
  outcome_by_action: Record<string, CalibrationOutcome>;
  outcome_all: CalibrationOutcome;
  what_if: { entry_raised_by: number; buys: number; share: number; months_with_buy: number; outcome: CalibrationOutcome }[];
  spearman: number | null;
  spearman_p: number | null;
  spearman_n: number;
  signals?: CalibrationSignal[];
  best_signal?: string | null;
  findings: string[];
  version: string;
}

export interface CalibrationSignal {
  key: string;
  label: string;
  rule: string;
  buys: number;
  share: number;
  months_with_buy: number;
  instruments: number;
  top_instruments: string[];
  outcome: CalibrationOutcome;
  first_half_excess: number | null;
  second_half_excess: number | null;
  stable: boolean;
  usable: number;
}

export interface SimPoint {
  as_of: string;
  value: number;
  cash_share: number;
}

export interface SimResult {
  key: string;
  label: string;
  start_value: number;
  end_value: number;
  total_return: number;
  annual_return: number | null;
  max_drawdown: number;
  trades: number;
  costs_eur: number;
  avg_cash_share: number;
  points: SimPoint[];
  buy_signal?: string | null;
  exit_rule?: string | null;
  avg_hold_months?: number | null;
  core?: string | null;
  half_returns?: (number | null)[];
  core_switches?: number;
  taxes_eur?: number | null;
  stamp_eur?: number | null;
  exit_tax_eur?: number | null;
}

export interface OutcomeDistribution {
  riferimento: string;
  percorsi: number;
  blocco_mesi: number;
  finestra_mesi: number;
  per_combinazione: Record<
    string,
    {
      mesi: number;
      rendimento_annuo: { p5: number; p50: number; p95: number };
      vantaggio_annuo: { p5: number; p50: number; p95: number };
      prob_sotto_indice_alla_fine: number;
      prob_perdita_alla_fine: number;
      prob_tre_anni_sotto_indice: number | null;
      storia_finestre_tre_anni_sotto: number | null;
    }
  >;
}

export interface OutOfSample {
  periodo_scelta: string[];
  periodo_giudizio: string[];
  combinazioni: number;
  scelta: string;
  scelta_seconda_meta: number;
  indice_seconda_meta: number;
  scelta_batte_indice: boolean;
  scelta_posto: number;
  prime_cinque: {
    chiave: string;
    prima_meta: number;
    seconda_meta: number;
    posto_seconda_meta: number;
    batte_indice_seconda_meta: boolean;
  }[];
  prime_cinque_battono_indice: number;
  mediana_seconda_meta: number;
  correlazione_di_rango: number | null;
}

export interface TrialReport {
  riferimento: string;
  prove_totali: number;
  prove_in_questa_taratura: number;
  prove_precedenti: number;
  migliore: string;
  migliore_regge: boolean;
  per_combinazione: Record<
    string,
    {
      sharpe_eccesso_annuo: number;
      soglia_annua: number;
      probabilita: number;
      probabilita_senza_correzione: number;
      mesi: number;
    }
  >;
}

export interface CalibrationResult {
  creata: string;
  anni: number;
  erp: number;
  riepilogo: CalibrationSummary;
  simulazione?: {
    capitale: number;
    versione: string;
    elenco_etf?: "usa" | "ucits";
    regole_vendita?: Record<string, string>;
    etf_base?: string | null;
    modi_liquidita?: Record<string, string>;
    etf_candidati?: Record<string, string>;
    pesi_modello?: { data: string; pesi: Record<string, number>; nota: string | null }[];
    pesi_varianti?: Record<string, { data: string; pesi: Record<string, number>; nota: string | null }[]>;
    tasso_liquidita?: string | null;
    imposte?: string | null;
    prove?: TrialReport | null;
    fuori_campione?: OutOfSample | null;
    distribuzione?: OutcomeDistribution | null;
    strategie?: {
      versione: string;
      etichette: Record<string, string>;
      ultimi_pesi: Record<string, { data: string; pesi: Record<string, number> }>;
    };
    risultati: SimResult[];
  };
  errori: string[];
  dati_incompleti?: string[];
  avvertenza: string;
  calc_run_id: number;
  universo_storico?: {
    campione: number;
    stati: Record<string, number>;
    etf: number;
    copertura: { data: string; titoli: number; esclusi: number }[];
  };
}

export interface HistoricalStockRow {
  id: string;
  stato: string;
  quotato: boolean | null;
  nome: string | null;
  cik: string | null;
  fonti: Record<string, string>;
  periodi: { dal: string; al: string | null }[];
  nota: string | null;
}

export interface HistoricalUniverse {
  pronto: boolean;
  dal: string | null;
  elenco_aggiornato_al: string | null;
  titoli: HistoricalStockRow[];
  etf: { id: string; nome: string; categoria: string; prezzi: boolean }[];
}

export interface CalibrationState {
  ultima: CalibrationResult | null;
  universo_storico_pronto?: boolean;
  in_corso: boolean;
  errore: string | null;
  fatti: number;
  totale: number;
}

export interface OperationalRow {
  id: string;
  sector: string | null;
  judgment: string;
  evaluable: boolean;
  zone: string | null;
  zone_label: string | null;
  quality: string | null;
  confidence_level: string | null;
  currency: string;
  price: number | null;
  price_date: string | null;
  price_eur: number | null;
  base_value: number | null;
  computed_entry: number | null;
  personal_entry: number | null;
  personal_note: string | null;
  personal_since: string | null;
  entry: number | null;
  entry_source: "tuo" | "calcolato" | null;
  distance_to_entry: number | null;
  momentum_12_1: number | null;
  sizing: Sizing;
  piano: BuyPlan;
  snapshot_id: number | null;
  scheda_del: string | null;
}

export interface Operational {
  as_of: string;
  regole: SizingRules;
  avvertenza: string;
  titoli: OperationalRow[];
  versione_modello: string;
}

export interface BuyAnswers {
  tesi: string;
  uscita: string;
  capisco_azienda: boolean;
  reggo_calo: boolean;
  non_fretta: boolean;
  letto_contro: boolean;
}

export interface CheckItem {
  key: string;
  label: string;
  state: "ok" | "attenzione" | "no" | "da_fare";
  detail: string;
  automatic: boolean;
}

export interface BuyCheck {
  id: string;
  as_of: string;
  avvertenza: string;
  esito: "pronto" | "con_riserve" | "non_pronto";
  esito_testo: string;
  voci: CheckItem[];
  prezzo: number | null;
  valuta: string;
  prezzo_eur: number | null;
  ingresso: number | null;
  ingresso_fonte: "tuo" | "calcolato" | null;
  importo_eur: number;
  azioni: number | null;
  gia_nel_titolo_eur: number;
  gia_nel_settore_eur: number;
  dimensione: Sizing;
  risposte: BuyAnswers;
  scheda_del: string | null;
  giudizio: string;
  salvata_id: number | null;
  salvata_il?: string;
}

export interface BuyCheckRequest {
  importo_eur: number | null;
  gia_nel_titolo_eur: number | null;
  gia_nel_settore_eur: number | null;
  risposte: BuyAnswers;
  salva: boolean;
}

// --- report settimanale (Fase 5.6, ADR 0037) ---

export interface ReportMove {
  titolo?: string;
  dal: string;
  al: string;
  rendimento: number;
}

export interface ReportCardChange {
  titolo: string;
  nuova: boolean;
  giudizio: string | null;
  zona: string | null;
  base: number | null;
  valuta: string | null;
  prima_giudizio?: string | null;
  prima_zona?: string | null;
  zona_cambiata?: boolean;
  giudizio_cambiato?: boolean;
  variazione_base?: number | null;
}

export interface ReportFacts {
  dal: string;
  al: string;
  titoli_con_prezzi: number;
  migliori: ReportMove[];
  peggiori: ReportMove[];
  riferimenti: Record<string, ReportMove>;
  schede_cambiate: ReportCardChange[];
  in_zona_acquisto: {
    titolo: string;
    zona: string;
    giudizio: string;
    prezzo: number | null;
    ingresso: number | null;
    valuta: string | null;
  }[];
  avvisi: { totale: number; per_tipo: Record<string, number>; testi: string[] };
  simulato: {
    valore_eur: number | null;
    totale: number | null;
    benchmark_totale: number | null;
    settimana: { portafoglio: number | null; benchmark: number | null };
  } | null;
  da_rivedere: { id: number; titolo: string; mesi: number }[];
  spesa_ai: { spesa: number; limite: number } | null;
}

export interface ReportStatement {
  testo: string;
  evidenze: string[];
  natura: string;
}

export interface WeeklyReport {
  id: number;
  creato: string;
  settimana: string;
  fatti: ReportFacts;
  ai: {
    stato: string;
    testo: { sintesi: ReportStatement[]; da_guardare: ReportStatement[]; conclusione: ReportStatement } | null;
    modello: string | null;
    costo_usd: number | null;
    frasi_tolte: number;
    nota: string;
  };
  invii: { il: string; inviato: boolean; con_ai: boolean; nota: string }[];
  messaggio: string;
}

export interface WeeklyReports {
  report: WeeklyReport[];
  versione_modello: string;
}

// --- fiscalita' italiana (ADR 0039) ---

export interface TaxLine {
  day: string;
  instrument: string;
  category: string;
  result_eur: number;
  kind: string;
  taxable_eur: number;
  offset_eur: number;
  tax_eur: number;
  note: string;
}

export interface TaxCarry {
  year: number;
  amount_eur: number;
  origin: string;
  scade: string;
}

export interface TaxResult {
  rules: string;
  regime: string;
  lines: TaxLine[];
  by_year: Record<string, { imposta: number; guadagni: number; perdite: number; zainetto_usato: number }>;
  tax_total_eur: number;
  zainetto: TaxCarry[];
  in_scadenza: TaxCarry[];
  expired: { year: number; amount_eur: number; origin: string }[];
  warnings: string[];
  categorie: Record<string, string>;
  avvertenza: string;
}

export interface PaperTax extends TaxResult {
  posizioni: {
    titolo: string;
    categoria: string;
    categoria_dedotta: boolean;
    valore_eur: number;
    risultato_eur: number;
    imposta_eur: number;
    zainetto_usato_eur: number;
    netto_eur: number;
    tipo: string;
  }[];
  bollo_stimato_eur?: number;
  idee_zainetto?: {
    instrument: string;
    category: string;
    gain_to_realize_eur: number;
    share_to_sell: number;
    loss_used_eur: number;
    tax_saved_eur: number;
  }[];
  simulato: {
    capitale_eur: number;
    valore_eur: number;
    rendimento_lordo: number | null;
    imposte_pagate_eur: number;
    imposte_latenti_eur: number;
    valore_dopo_imposte_eur: number;
    rendimento_dopo_imposte: number | null;
  } | null;
  nota_dividendi?: string;
}

export interface TaxOperation {
  day: string;
  instrument: string;
  category: string;
  side: "acquisto" | "vendita";
  quantity: number;
  amount_eur: number;
  fees_eur: number;
}

export interface TaxCalc extends TaxResult {
  vendite: { day: string; instrument: string; result_eur: number; proceeds_eur: number; cost_eur: number }[];
  posizioni_rimaste: Record<string, { quantita: number; costo_eur: number }>;
}

// --- notizie per titolo (ADR 0035, 0036, 0038, 0052) ---

export interface NewsAi {
  riguarda: "si" | "in_parte" | "no" | null;
  argomento: string | null;
  tono: "positivo" | "negativo" | "neutro" | "misto" | null;
  rilevanza: "alta" | "media" | "bassa" | null;
  modello: string;
  classificata: string;
}

export interface NewsStory {
  pubblicata: string;
  ora_stimata: boolean;
  seduta_reazione: string | null;
  momento: string;
  tipo: "ufficiale" | "notizia";
  titolo: string;
  sintesi: string;
  url: string;
  testata: string;
  fonte: string;
  argomento: string;
  argomento_nome: string;
  ai: NewsAi | null;
  fonti: string[];
  altre_versioni: { fonte: string; testata: string; titolo: string; url: string; pubblicata: string }[];
}

export interface NewsViewData {
  instrument: string;
  dal: string;
  borsa: string;
  riepilogo: {
    storie: number;
    notizie: number;
    ufficiali: number;
    classificate_ai: number;
    tono_ultimi_giorni: { giorni: number; positive: number; negative: number; neutre: number; miste: number; nota: string };
  };
  storie: NewsStory[];
  limiti: string[];
  avvertenza: string;
}

export interface NextEarnings {
  data: string;
  ora: string;
  ora_testo: string;
  giorni: number;
  stima: boolean;
  fonte: string;
  trimestre: string | null;
  nota: string;
}

export interface NewsMove {
  seduta: string;
  movimento_anomalo: number;
  volte_deviazione_tipica: number;
  rendimento_titolo: number;
  rendimento_indice: number;
  beta: number;
  anomalo: boolean;
}

export interface NewsBrief {
  titolo: string;
  tipo: string;
  argomento: string;
  tono: string | null;
  rilevanza: string | null;
  url: string;
  testata: string;
  pubblicata: string;
}

export interface NewsMoves {
  instrument: string;
  indice: string;
  prossimi_risultati: NextEarnings | null;
  sedute: NewsMove[];
  movimenti_forti: (NewsMove & { notizie: NewsBrief[] })[];
  nota: string;
}

export interface NewsImpactGroup {
  nome: string;
  eventi: number;
  movimento_medio: number | null;
  volte_giorno_normale: number | null;
  peso_significativo: boolean;
  car_medio: Record<string, number | null>;
  direzione_p: number | null;
  continuazione: number | null;
  continuazione_p: number | null;
}

export interface NewsImpact {
  instrument: string;
  indice: string;
  dal: string;
  al: string;
  lettura: string[];
  per_argomento: Record<string, NewsImpactGroup>;
  per_tono: Record<string, NewsImpactGroup>;
  metodo: string;
  avvertenza: string;
}

export interface NewsFeed {
  giorni: number;
  titoli: {
    instrument: string;
    prossimi_risultati: NextEarnings | null;
    ultimo_movimento: NewsMove | null;
    tono: NewsViewData["riepilogo"]["tono_ultimi_giorni"];
    storie_totali: number;
    notizie: NewsBrief[];
  }[];
  nota: string;
}

// --- PAC e obiettivi (ADR 0040) ---

export interface PacOutcome {
  start: string;
  end: string;
  payments: number;
  invested_eur: number;
  value_eur: number;
  fees_eur: number;
  stamp_eur: number;
  tax_eur: number;
  net_value_eur: number;
  irr: number | null;
  max_drawdown_value: number;
  worst_loss_vs_invested: number;
  lump_value_eur: number;
  lump_net_value_eur: number;
  lump_irr: number | null;
  curve?: { day: string; invested: number; value: number }[];
}

export interface PacResult {
  titolo: string;
  pac: PacOutcome;
  trimestrale: PacOutcome;
  con_regole?: PacOutcome & { cash_left_eur: number; boosted: number; reduced: number };
  finestre: {
    prove: number;
    anni?: number;
    quota_sopra_versato?: number;
    quota_meglio_di_unica_soluzione?: number;
    irr_peggiore?: number | null;
    irr_mediano?: number | null;
    irr_migliore?: number | null;
  };
  storico_dal: string;
  note: string[];
  avvertenza: string;
}

export interface GoalOutcome {
  variant: string;
  mean_annual_return: number;
  probability: number;
  final_real_percentiles: Record<string, number>;
  path_real_percentiles: Record<string, number>[];
  invested_eur: number;
  shortfall_median_eur: number | null;
  monthly_for_80: number | null;
}

export interface NetDividendRow {
  id: string;
  tipo: string;
  paese: string | null;
  valuta: string;
  dividendi_12_mesi: number;
  pagamenti: number;
  prezzo: number;
  rendimento_lordo: number;
  rendimento_netto: number;
  rendimento_netto_con_rimborso: number;
  ritenuta_estera: number;
  imposta_italiana: number;
  aliquota_effettiva: number;
  aliquota_effettiva_con_rimborso: number;
  recuperabile_per_azione: number;
  nota: string;
}

export interface NetDividends {
  titoli: NetDividendRow[];
  ritenute: { country: string; name: string; statutory: number; reduced: number; how: string }[];
  aliquota_italiana: number;
  w8ben: boolean;
  versione_regole: string;
  avvertenza: string;
}

export interface UcitsComparison {
  dal: string;
  al: string;
  mesi: number;
  rendimento_annuo_usa: number;
  rendimento_annuo_europeo: number;
  differenza_annua: number;
  scarto_di_inseguimento: number;
  correlazione: number | null;
  per_anno: { anno: number; mesi: number; usa: number; europeo: number; differenza: number }[];
}

export interface UcitsPair {
  usa: string;
  ucits: string;
  nome: string;
  isin: string;
  indice: string;
  ter: number;
  replica: string;
  dividendi: string;
  dal: string;
  borsa_italiana: string | null;
  xetra: string | null;
  fiscale: string;
  nota_fiscale?: string;
  fonte: string;
  confronto: UcitsComparison | null;
  motivo: string | null;
}

export interface UcitsResult {
  coppie: UcitsPair[];
  verificato: string | null;
  avvertenza: string;
}

/** Un ETF europeo dell'elenco scelto (ADR 0151). */
export interface UcitsEtf {
  id: string;
  nome: string;
  isin: string;
  indice: string;
  categoria: string;
  paese: string;
  ter: number;
  dimensione_mln_eur: number;
  replica: string;
  dividendi: string;
  valuta_fondo: string;
  coperto_eur: boolean;
  dal: string;
  borsa_italiana: string | null;
  xetra: string | null;
  yahoo: string;
  valuta: string;
  fiscale: string;
  dati_al: string;
  fonte: string;
  in_watchlist: boolean;
  prezzi_dal: string | null;
  prezzi_al: string | null;
}

export interface CrashPlan {
  index: string;
  steps: { drop: number; plan: string }[];
  written_at?: string | null;
}

export interface CrashPlanView {
  piano: CrashPlan;
  livelli_suggeriti: number[];
  stato: { indice: string; massimo: string; ultimo: string; calo: number } | null;
  motivo: string | null;
  scattati: number[];
}

export interface RegimeMonth {
  month: string;
  phase: string | null;
  cfnai: number | null;
  cfnai_change_3m: number | null;
  recession_signal: boolean;
  stress: string | null;
  vix: number | null;
  vix_pct: number | null;
  credit_spread: number | null;
  credit_pct: number | null;
  valuation: string | null;
  cape: number | null;
  cape_pct: number | null;
}

export interface RegimeStats {
  mesi: number;
  media: number;
  positivi: number;
  t: number | null;
}

/** Salute del mercato: partecipazione dei titoli dell'S&P 500 (ADR 0075). */
export interface MarketBreadth {
  stato: "ampia" | "media" | "stretta" | "non_valutabile";
  motivo?: string;
  nota: string;
  regole?: string;
  giorno?: string;
  titoli?: number;
  sopra_200?: number;
  massimi_52s?: number;
  minimi_52s?: number;
  media_10g_massimi_meno_minimi?: number;
  percentile_storico?: number | null;
  storia_dal?: string | null;
  indice_dal_massimo?: number | null;
  divergenza?: boolean;
  sp500_12m?: number | null;
  pesi_uguali_12m?: number | null;
  concentrazione?: number | null;
  trainato_da_pochi?: boolean;
  storico?: { giorno: string; sopra_200: number; massimi: number; minimi: number }[];
  calcolata_il?: string | null;
}

/** Premio al rischio implicito dell'S&P 500 (ADR 0076). */
export interface RiskPremium {
  stato: "basso" | "nella_media" | "alto" | "non_valutabile";
  motivo?: string;
  nota: string;
  regole: string;
  giorno?: string;
  cape_mese?: string;
  cape_oggi?: number;
  cape_portato_a_oggi?: boolean;
  rendimento_atteso_reale?: number;
  tasso_reale_10a?: number | null;
  tasso_nominale_10a?: number | null;
  premio?: number;
  premio_nominale?: number | null;
  percentile_storico?: number | null;
  media_storica?: number | null;
  storico?: { mese: string; premio: number }[];
}

export interface RecessionMonth {
  mese: string;
  spread: number;
  probabilita: number;
  per_il_mese: string;
}

/** Probabilita' di recessione dalla curva dei tassi (ADR 0077). */
export interface RecessionProbability {
  stato: "ok" | "non_valutabile";
  motivo?: string;
  nota: string;
  regole: string;
  mese_completo?: RecessionMonth;
  mese_in_corso?: RecessionMonth | null;
  massimo_12_mesi?: number;
  curva_invertita?: boolean;
  storico?: RecessionMonth[];
}

export interface SeasonQuarter {
  trimestre: string;
  chiuso_il: string;
  in_corso: boolean;
  universo: number;
  riportati: number;
  confrontabili: number;
  quota_utile_in_crescita: number | null;
  quota_ricavi_in_crescita: number | null;
  crescita_utili_aggregata: number | null;
  crescita_ricavi_aggregata: number | null;
  titoli: { id: string; utile_sopra_anno_prima: boolean | null; crescita_utile: number | null; crescita_ricavi: number | null }[];
}

/** Stagione delle trimestrali (ADR 0090). */
export interface EarningsSeason {
  trimestri: SeasonQuarter[];
  ultimo?: SeasonQuarter;
  motivo?: string;
  nota: string;
}

/** Inflazione personale contro quella ufficiale (ADR 0079). */
export interface PersonalInflation {
  stato: "ok" | "solo_ufficiale" | "non_valutabile";
  motivo?: string;
  nota: string;
  mese?: string;
  ufficiale_12m?: number | null;
  personale_12m?: number;
  differenza_12m?: number | null;
  cumulata_personale?: number | null;
  cumulata_ufficiale?: number | null;
  dal?: string | null;
  capitoli?: { capitolo: string; nome: string; variazione_12m: number | null; peso: number; contributo: number | null }[];
  serie?: { mese: string; personale: number; ufficiale: number }[];
  pesi_senza_dati?: string[];
}

export type LiquidityChanges = { "4_settimane": number | null; "13_settimane": number | null; "52_settimane": number | null };

/** Liquidita' delle banche centrali (ADR 0080). */
export interface CentralBankLiquidity {
  stato: "espansione" | "contrazione" | "non_valutabile";
  motivo?: string;
  nota: string;
  regole: string;
  giorno?: string;
  fed?: number;
  fed_variazioni?: LiquidityChanges;
  netta?: number | null;
  netta_variazioni?: LiquidityChanges;
  bce?: number | null;
  bce_giorno?: string | null;
  bce_variazioni?: LiquidityChanges;
  sp500_variazioni?: LiquidityChanges;
  storico?: { giorno: string; fed: number; netta: number | null; bce: number | null; sp500: number | null }[];
}

/** Verifica dei numeri scritti dall'AI (ADR 0081). */
export interface AiNumberCheck {
  giorni: number;
  nota: string;
  frasi_controllate: number;
  frasi_con_errori: number;
  quota_errori: number | null;
  lavori: { tipo: string; nome: string; testi: number; frasi_controllate: number; frasi_con_errori: number; quota_errori: number | null; per_regola: Record<string, number> }[];
  esempi: { quando: string; tipo: string; titolo: string; dove: string; regola: string; dettaglio: string }[];
}

export interface MovePeriod {
  giorni: number;
  dal: string;
  movimento: number;
  mercato: number;
  settore: number | null;
  titolo: number;
  z_titolo: number | null;
  insolito: boolean;
  causa_principale: "mercato" | "settore" | "titolo";
}

/** Perche' si e' mosso un titolo (ADR 0082). */
export interface WhyMoved {
  stato: "ok" | "non_valutabile";
  motivo?: string;
  nota: string;
  giorno?: string;
  mercato: string;
  settore: string | null;
  beta_mercato?: number;
  beta_settore?: number | null;
  periodi?: MovePeriod[];
  notizie: { giorno: string; titolo: string }[];
}

export interface WhyMovedText {
  testo: string | null;
  riusato: boolean;
  costo_usd: number;
  nota?: string | null;
}

/** Cosa mi sono perso (ADR 0083). */
export interface Absence {
  stato: "ok" | "breve";
  dal: string;
  giorni: number;
  mercato: { indice: string; movimento: number | null }[];
  posizioni: { titolo: string; movimento: number | null; giudizio: string | null }[];
  giudizi_cambiati: {
    titolo: string;
    prima: string;
    zona_prima: string | null;
    ora: string;
    zona_ora: string | null;
    in_portafoglio: boolean;
  }[];
  nuove_schede: string[];
  movimenti_maggiori: { titolo: string; movimento: number }[];
  titoli_oltre_5: number;
  avvisi_per_tipo: Record<string, number>;
  avvisi: { tipo: string; titolo: string; testo: string; quando: string }[];
  avvisi_totali: number;
  niente_di_nuovo: boolean;
  nota: string;
}

export interface AbsenceText {
  testo: string | null;
  riusato: boolean;
  costo_usd: number;
  nota?: string | null;
}

/** Confronto ragionato tra due titoli (ADR 0084). */
export interface CompareData {
  a: string;
  b: string;
  righe: { id: string; voce: string; a: string | null; b: string | null; meglio: "a" | "b" | "pari" | null }[];
  vantaggi: { a: number; b: number; pari: number };
  schede: Record<string, string>;
  valutabili: boolean;
  nota: string;
}

export interface CompareText {
  testo: {
    sintesi: string;
    punti: { tema: string; a_favore: "A" | "B" | "pari"; perche: string }[];
    da_controllare: string;
  } | null;
  riusato: boolean;
  costo_usd: number;
  nota?: string | null;
}

/** Bilancio del trimestre personale (ADR 0085). */
export interface QuarterOutcome {
  titolo: string;
  azione: string;
  giorno: string;
  rendimento: number | null;
  eccesso: number | null;
}

export interface QuarterReview {
  trimestre: string;
  anno: number;
  numero: number;
  in_corso: boolean;
  dal: string;
  al: string;
  portafoglio: number | null;
  benchmark: number | null;
  differenza: number | null;
  ordini_eseguiti: number;
  acquisti: number;
  vendite: number;
  realizzato_eur: number;
  costi_eur: number;
  decisioni: number;
  decisioni_per_azione: Record<string, number>;
  revisioni: number;
  attese: number;
  attese_annullate: number;
  migliori: QuarterOutcome[];
  peggiori: QuarterOutcome[];
  decisioni_nella_direzione_giusta: number;
  decisioni_valutate: number;
  abitudini: string[];
  vuoto: boolean;
  nota: string;
}

export interface QuarterText {
  testo: { sintesi: string; ha_funzionato: string; non_ha_funzionato: string; regola: string } | null;
  riusato: boolean;
  costo_usd: number;
  nota?: string | null;
}

/** Revisione della quarantena (ADR 0086). */
export interface QuarantineGroup {
  chiave: string;
  fonte: string;
  motivo: string;
  righe: number;
  entita: number;
  esempi: { entita: string; motivo: string }[];
  ripristinabili: number;
  dal: string;
  al: string;
}

export interface QuarantineData {
  righe_aperte: number;
  gruppi: QuarantineGroup[];
  nota: string;
}

/** Pagina "Oggi" (ADR 0094). */
export interface TodayData {
  mercato: Absence["mercato"];
  posizioni: Absence["posizioni"];
  giudizi_cambiati: Absence["giudizi_cambiati"];
  nuove_schede: string[];
  movimenti_maggiori: Absence["movimenti_maggiori"];
  titoli_oltre_5: number;
  avvisi: Absence["avvisi"];
  avvisi_totali: number;
  notizie: { titolo: string; notizie: { titolo: string; tipo: string; argomento: string; tono: string | null; url: string; testata: string; pubblicata: string }[] }[];
  risultati_in_arrivo: { titolo: string; data: string; giorni: number; ora_testo: string; stima: boolean }[];
  movimenti_anomali: { titolo: string; seduta: string; rendimento_titolo: number; volte_deviazione_tipica: number }[];
  niente_di_nuovo: boolean;
  dal: string;
  as_of: string;
  nota: string;
}

/** Confronto affiancato (ADR 0095). */
export interface SideColumn {
  id: string;
  valuta: string;
  settore: string | null;
  tipo: "titolo" | "etf_o_indice";
  dal: string | null;
  rendimento_1a: number | null;
  rendimento_3a: number | null;
  rendimento_5a: number | null;
  volatilita_1a: number | null;
  perdita_massima_5a: number | null;
  scheda: {
    giudizio: string | null;
    zona: string | null;
    qualita: number | null;
    prezzo: number | null;
    rischio: number | null;
    rialzo_base: number | null;
    pe: number | null;
    rendimento_fcf: number | null;
    roic: number | null;
    margine_operativo: number | null;
    debito_netto_ebitda: number | null;
  } | null;
}

export interface SideBySide {
  colonne: SideColumn[];
  correlazioni: Record<string, Record<string, number | null>>;
  nota: string;
}

export interface Regimes {
  attuale: RegimeMonth | null;
  storico: RegimeMonth[];
  per_fase: Record<string, Record<string, Record<string, RegimeStats>>>;
  etichette: Record<string, string[]>;
  strumenti: Record<string, string>;
  fonti: Record<string, string>;
  dati_mancanti: string[];
  versione_modello: string;
  avvertenza: string;
}

export interface GoalResult {
  dati: { mesi: number; dal: string | null; al: string | null; pesi: Record<string, number>; note: string[] };
  storico: GoalOutcome;
  prudente: GoalOutcome;
  ipotesi: Record<string, number>;
  avvertenza: string;
}

// --- modalita' guidate (ADR 0055) ---

export type ModeKey = "pilota" | "nucleo_satellite" | "fattori" | "cacciatore" | "prudente";

export interface ModeInfo {
  nome: string;
  per_chi: string;
  cosa_fa: string;
  metodi: string[];
  tempo: string;
}

export interface ModeProduct {
  id: string;
  nome: string;
  isin: string;
  codice: string;
  ter: number;
  dividendi: string;
  fiscale: string;
  dati: string;
  nota_dati: string;
  fonte: string;
}

export interface InvestorProfile {
  obiettivo: "pensione" | "casa" | "figli" | "crescita" | "altro";
  anni: number;
  calo_massimo: number;
  tempo: "minimo" | "poco" | "medio" | "molto";
  aziende: boolean;
  iniziale_eur: number;
  mensile_eur: number;
  obiettivo_eur: number | null;
}

export interface ModeHolding {
  valore_eur: number;
  versato_eur: number | null;
}

export interface SavedModes {
  profilo: InvestorProfile;
  modalita: ModeKey;
  posizioni: Record<string, ModeHolding>;
  commissione_eur: number;
  aggiornato: string | null;
}

export interface PromotionCheck {
  prova: string;
  superata: boolean | null;
  dettaglio: string;
}

export interface Promotion {
  scelta: string | null;
  verdetti: { strategia: string; promossa: boolean; margine: number | null; controlli: PromotionCheck[] }[];
  taratura_breve: number | null;
  taratura_lunga: number | null;
  pesi: { data: string; pesi: Record<string, number> } | null;
  avvisi: string[];
}

export interface ModesOverview {
  modalita: Record<ModeKey, ModeInfo>;
  prodotti: Record<string, ModeProduct>;
  verificato: string | null;
  tempi: Record<string, string>;
  promozione: Promotion;
  nomi_strategie: Record<string, string>;
  salvato: SavedModes | null;
  avvertenza: string;
}

export interface ModeSuggestion {
  consigliata: ModeKey;
  motivo: string;
  alternative: ModeKey[];
  avvisi: string[];
  quote: Record<string, number>;
  obiettivo: (GoalResult & { note_modalita: string[] }) | null;
  obiettivo_motivo: string | null;
}

export interface ModeOrder {
  id: string;
  nome: string;
  gruppo: string;
  azione: "compra" | "vendi";
  importo_eur: number;
  motivo: string;
  imposta_stimata_eur: number | null;
  isin: string | null;
  codice: string | null;
}

export interface ModePlan {
  modalita: ModeKey;
  nome: string;
  mese: string;
  piano: {
    versamento_eur: number;
    totale_attuale_eur: number;
    totale_dopo_eur: number;
    ordini: ModeOrder[];
    pesi: {
      id: string;
      nome: string;
      gruppo: string;
      obiettivo: number;
      attuale: number | null;
      dopo: number;
      valore_eur: number;
      valore_dopo_eur: number;
    }[];
    fuori_modalita: Record<string, number>;
    ribilanciamento_con_vendite: boolean;
    avvisi: string[];
  };
  note: string[];
  dettagli: { satellite: { strategia: string; data_pesi: string; nome: string } | null; occasioni: string[] | null };
  avvertenza: string;
}

// --- arena (ADR 0090) ---

export interface ArenaRow {
  key: string;
  nome: string;
  gruppo: "modalita" | "indice" | "professionista" | "strategia";
  finale_eur: number;
  rendimento_annuo: number;
  calo_massimo: number;
  meta: (number | null)[];
  vs_riferimento: number | null;
  batte_riferimento_in_entrambe: boolean | null;
  posto: number;
  nota: string | null;
}

export interface ArenaResult {
  dal: string | null;
  al: string | null;
  anni: number;
  riferimento: string;
  righe: ArenaRow[];
  esclusi: Record<string, string>;
  professionisti_battuti: Record<string, { battuti: number; su: number }>;
  senza_dati: Record<string, string>;
  nucleo: string | null;
  spiva: {
    data: string;
    righe: { categoria: string; anni: number; peggio_dell_indice: number; fonte: string }[];
    persistenza: string;
    fonte_persistenza: string;
  } | null;
  avvertenza: string;
}

// --- copia i maestri (ADR 0091) ---

export interface MastersOverview {
  dati: boolean;
  nota?: string;
  lista?: { ticker: string; punteggio: number; gestori: string[] }[];
  gestori?: {
    cik: string;
    nome: string;
    persona: string | null;
    ultimo_deposito: string | null;
    trimestre: string | null;
    posizioni: { nome: string; ticker: string | null; peso: number; con_prezzi: boolean }[];
    errore: string | null;
  }[];
  cusip?: { totali: number; con_ticker: number };
  prezzi?: { ok: number; senza_prezzi: string[] };
  avvertenza: string;
}

// --- strategie d'investimento (ADR 0100) ---
export interface StrategyCheck {
  prova: string;
  superata: boolean | null;
  dettaglio: string;
}

export interface StrategyNumbers {
  anni: number;
  rendimento_annuo: number | null;
  meta: (number | null)[] | null;
  volatilita: number | null;
  perdita_massima: number | null;
  indice: {
    rendimento_annuo: number | null;
    meta: (number | null)[] | null;
    volatilita: number | null;
    perdita_massima: number | null;
  };
}

export interface StrategyTest {
  chiave: string;
  nome: string;
  esito: "batte" | "pari_meno_rischio" | "non_supera" | "incompleta" | "non_provata" | "riferimento";
  dieci_anni: StrategyNumbers | null;
  sedici_anni: StrategyNumbers | null;
  controlli: StrategyCheck[];
  controlli_rischio: StrategyCheck[];
}

export interface StrategyCard {
  id: string;
  titolo: string;
  famiglia: string;
  esito: string;
  esito_nome: string;
  origine: string;
  autori: string;
  sommario: string;
  prove: StrategyTest[];
}

export interface StrategyLibrary {
  schede: StrategyCard[];
  famiglie: string[];
  esiti: Record<string, string>;
  tarature: {
    dieci_anni: { id: number; creata: string } | null;
    sedici_anni: { id: number; creata: string } | null;
  };
  regole: { pari_margine: number; volatilita_massima: number };
  avvertenza: string;
}

export interface StrategyDetail extends Omit<StrategyCard, "sommario"> {
  testo: string;
  avvertenza: string;
}

export const api = {
  watchlist: () => call<WatchItem[]>("/watchlist"),
  scenarioAsk: (testo: string) =>
    call<ScenarioAnswer>("/scenario", { method: "POST", body: JSON.stringify({ testo }) }),
  scenarioImpact: (shocks: ScenarioShocks) =>
    call<ScenarioImpact>("/scenario/impact", { method: "POST", body: JSON.stringify(shocks) }),
  scenarioHistory: () => call<ScenarioHistoryItem[]>("/scenario/history"),
  sensitivities: (ids?: string[], asOf?: string) =>
    call<SensitivityData>(`/sensitivities${q({ titoli: ids?.join(","), as_of: asOf })}`),
  peers: (id: string, asOf?: string) =>
    call<PeersData>(`/instruments/${encodeURIComponent(id)}/peers${q({ as_of: asOf })}`),
  risks: (id: string, asOf?: string) =>
    call<RisksData>(`/instruments/${encodeURIComponent(id)}/risks${q({ as_of: asOf })}`),
  pay: (id: string, asOf?: string) =>
    call<PayData>(`/instruments/${encodeURIComponent(id)}/pay${q({ as_of: asOf })}`),
  whyMoved: (id: string, asOf?: string) =>
    call<WhyMoved>(`/instruments/${encodeURIComponent(id)}/why-moved${q({ as_of: asOf })}`),
  whyMovedExplain: (id: string, giorni: number) =>
    call<WhyMovedText>(`/instruments/${encodeURIComponent(id)}/why-moved/explain`, {
      method: "POST",
      body: JSON.stringify({ giorni }),
    }),
  absence: (dal: string) => call<Absence>(`/absence${q({ dal })}`),
  absenceExplain: (dal: string) =>
    call<AbsenceText>(`/absence/explain`, { method: "POST", body: JSON.stringify({ dal }) }),
  compare: (a: string, b: string) => call<CompareData>(`/compare${q({ a, b })}`),
  compareExplain: (a: string, b: string) =>
    call<CompareText>(`/compare/explain`, { method: "POST", body: JSON.stringify({ a, b }) }),
  quarterReview: (anno?: number, trimestre?: number) =>
    call<QuarterReview>(`/journal/quarter${q({ anno, trimestre })}`),
  quarterExplain: (anno: number, trimestre: number) =>
    call<QuarterText>(`/journal/quarter/explain`, { method: "POST", body: JSON.stringify({ anno, trimestre }) }),
  quarantine: () => call<QuarantineData>(`/quarantine`),
  quarantineResolve: (chiave: string, azione: "scarta" | "accetta") =>
    call<{ righe: number; prezzi_salvati: number }>(`/quarantine/resolve`, {
      method: "POST",
      body: JSON.stringify({ chiave, azione }),
    }),
  today: () => call<TodayData>(`/today`),
  bondCalc: (p: { prezzo: number; cedola: number; scadenza: string; acquisto?: string; frequenza: number; aliquota: number; deposito?: number }) =>
    call<BondCalc>(`/bond-calc${q(p)}`),
  whatIf: (p: { id: string; dal: string; importo: number; confronto: string; commissione: number }) =>
    call<WhatIf>(`/what-if${q(p)}`),
  sideBySide: (ids: string[]) => call<SideBySide>(`/side-by-side${q({ ids: ids.join(",") })}`),
  segments: (id: string, asOf?: string) =>
    call<SegmentsData>(`/instruments/${encodeURIComponent(id)}/segments${q({ as_of: asOf })}`),
  quarterReport: (id: string, asOf?: string) =>
    call<QuarterReport>(`/instruments/${encodeURIComponent(id)}/quarter-report${q({ as_of: asOf })}`),
  quarterReportExplain: (id: string) =>
    call<QuarterReportText>(`/instruments/${encodeURIComponent(id)}/quarter-report/explain`, { method: "POST" }),
  shortInterest: (id: string, asOf?: string) =>
    call<ShortInterest>(`/instruments/${encodeURIComponent(id)}/short-interest${q({ as_of: asOf })}`),
  earningsQuality: (id: string, asOf?: string) =>
    call<EarningsQuality>(`/instruments/${encodeURIComponent(id)}/earnings-quality${q({ as_of: asOf })}`),
  analogs: (id: string, p: { mesi: number; dopo: number; esteso: boolean; as_of?: string }) =>
    call<Analogs>(`/instruments/${encodeURIComponent(id)}/analogs${q({ ...p, esteso: p.esteso ? "true" : undefined })}`),
  seasonality: (id: string, asOf?: string) =>
    call<Seasonality>(`/instruments/${encodeURIComponent(id)}/seasonality${q({ as_of: asOf })}`),
  insider: (id: string, asOf?: string) =>
    call<InsiderData>(`/instruments/${encodeURIComponent(id)}/insider${q({ as_of: asOf })}`),
  redFlags: (id: string, asOf?: string) =>
    call<RedFlagsData>(`/instruments/${encodeURIComponent(id)}/red-flags${q({ as_of: asOf })}`),
  liquidity: (id: string, importoEur?: number, asOf?: string) =>
    call<LiquidityData>(`/instruments/${encodeURIComponent(id)}/liquidity${q({ importo_eur: importoEur, as_of: asOf })}`),
  news: (id: string, days = 90, asOf?: string) =>
    call<NewsViewData>(`/instruments/${encodeURIComponent(id)}/news${q({ days, as_of: asOf })}`),
  newsMoves: (id: string, days = 90, asOf?: string) =>
    call<NewsMoves>(`/instruments/${encodeURIComponent(id)}/news-moves${q({ days, as_of: asOf })}`),
  newsImpact: (id: string, asOf?: string) =>
    call<NewsImpact>(`/instruments/${encodeURIComponent(id)}/news-impact${q({ as_of: asOf })}`),
  newsFeed: (days = 7) => call<NewsFeed>(`/news/feed${q({ days })}`),
  prices: (id: string, days = 730, asOf?: string) =>
    call<Prices>(`/instruments/${encodeURIComponent(id)}/prices${q({ days, as_of: asOf })}`),
  intraday: (id: string, periodo: Intraday["range"]) =>
    call<Intraday>(`/instruments/${encodeURIComponent(id)}/intraday${q({ periodo })}`),
  technical: (id: string, asOf?: string, years = 3) =>
    call<Technical>(`/instruments/${encodeURIComponent(id)}/technical${q({ as_of: asOf, years })}`),
  statistics: (id: string, asOf?: string) =>
    call<Statistics>(`/instruments/${encodeURIComponent(id)}/statistics${q({ as_of: asOf })}`),
  estimates: (id: string, asOf?: string) =>
    call<AnalystEstimates>(`/instruments/${encodeURIComponent(id)}/estimates${q({ as_of: asOf })}`),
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
  instrumentAi: (id: string) => call<InstrumentAi>(`/ai/instruments/${encodeURIComponent(id)}`),
  aiComment: (titolo: string, forza = false) =>
    call<AiComment>("/ai/comment", { method: "POST", body: JSON.stringify({ titolo, forza }) }),
  aiDevil: (titolo: string, approfondito = false) =>
    call<AiComment>("/ai/devil", { method: "POST", body: JSON.stringify({ titolo, approfondito }) }),
  historicalUniverse: () => call<HistoricalUniverse>("/historical-universe"),
  instrumentInfo: (id: string) => call<GeneralItem>(`/instruments/${encodeURIComponent(id)}/info`),
  generalList: () => call<{ strumenti: GeneralItem[] }>("/general-list"),
  firstRun: () => call<FirstRun>("/first-run"),
  lookThrough: (posizioni: LookThroughInput[]) =>
    call<LookThrough>("/look-through", {
      method: "POST",
      body: JSON.stringify({ posizioni }),
    }),
  brokerImport: (testo: string) =>
    call<BrokerImport>("/broker-import", { method: "POST", body: JSON.stringify({ testo }) }),
  chartNotes: (id: string) =>
    call<{ id: string; note: ChartNote[] }>(`/instruments/${encodeURIComponent(id)}/chart-notes`),
  addChartNote: (id: string, note: { data: string; testo: string; prezzo?: number | null }) =>
    call<ChartNote>(`/instruments/${encodeURIComponent(id)}/chart-notes`, {
      method: "POST",
      body: JSON.stringify(note),
    }),
  deleteChartNote: (id: string, noteId: string) =>
    call<{ id: string }>(`/instruments/${encodeURIComponent(id)}/chart-notes/${encodeURIComponent(noteId)}`, {
      method: "DELETE",
    }),
  labels: () => call<{ etichette: LabelGroup[]; strumenti: Record<string, string[]> }>("/labels"),
  setLabels: (id: string, etichette: string[]) =>
    call<{ id: string; etichette: string[] }>(`/labels/${encodeURIComponent(id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ etichette }),
    }),
  search: (text: string) => call<{ q: string; risultati: SearchHit[] }>(`/search${q({ q: text, limite: 8 })}`),
  addToWatchlist: (id: string) =>
    call<{ id: string }>("/watchlist/aggiunti", { method: "POST", body: JSON.stringify({ id }) }),
  removeFromWatchlist: (id: string) =>
    call<{ id: string }>(`/watchlist/aggiunti/${encodeURIComponent(id)}`, { method: "DELETE" }),
  calibration: () => call<CalibrationState>("/calibration"),
  calibrationStart: (anni: number, universo_storico = false, imposte = true, capitale: number | null = null, etf_europei = false) =>
    call<{ avviata: boolean; anni: number }>("/calibration", {
      method: "POST",
      body: JSON.stringify({ anni, universo_storico, imposte, capitale, etf_europei }),
    }),
  aiTrial: (mostra = false) => call<Trial>(`/ai/trial${q({ mostra: mostra ? "true" : undefined })}`),
  aiTrialStart: (titoli = 10) =>
    call<{ avviata: boolean; titoli: number; costo_massimo_usd: number }>("/ai/trial", {
      method: "POST",
      body: JSON.stringify({ titoli }),
    }),
  aiTrialRate: (id: number, voto: number, nota = "") =>
    call<{ id: number }>(`/ai/trial/ratings/${id}`, { method: "POST", body: JSON.stringify({ voto, nota }) }),
  sp500: (anni: number) => call<IndexMembers>(`/index/sp500${q({ anni })}`),
  screenerFields: () => call<ScreenField[]>("/screener/fields"),
  screenQuestion: (domanda: string) =>
    call<ScreenQuestion>("/screener/question", { method: "POST", body: JSON.stringify({ domanda }) }),
  screen: (id: number) => call<Screen>(`/screener/${id}`),
  runScreen: (specifica: unknown, asOf?: string) =>
    call<Screen>(`/screener${q({ as_of: asOf })}`, { method: "POST", body: JSON.stringify({ specifica }) }),
  portfolios: () => call<PortfolioListItem[]>("/portfolio"),
  portfolio: (id: number) => call<Portfolio>(`/portfolio/${id}`),
  runPortfolio: (specifica: unknown, asOf?: string) =>
    call<Portfolio>(`/portfolio${q({ as_of: asOf })}`, { method: "POST", body: JSON.stringify({ specifica }) }),
  backtests: () => call<BacktestListItem[]>("/backtest"),
  backtest: (id: number) => call<Backtest>(`/backtest/${id}`),
  strategies: () => call<StrategyInfo[]>("/backtest/strategies"),
  runBacktest: (specifica: unknown, apriCassaforte: boolean) =>
    call<Backtest>("/backtest", {
      method: "POST",
      body: JSON.stringify({ specifica, apri_cassaforte: apriCassaforte }),
    }),
  decisions: (asOf?: string) => call<Decisions>(`/decisions${q({ as_of: asOf })}`),
  runDecisions: (titoli?: string[]) =>
    call<Decisions>("/decisions", { method: "POST", body: JSON.stringify({ titoli: titoli ?? null }) }),
  decisionHistory: (id: string) => call<DecisionHistory>(`/instruments/${encodeURIComponent(id)}/decision-history`),
  paper: () => call<Paper>("/paper"),
  paperOrder: (body: { titolo: string; lato: string; importo_eur: number | null; tutto: boolean; nota: string }) =>
    call<{ id: number }>("/paper/orders", { method: "POST", body: JSON.stringify(body) }),
  paperCancel: (id: number) => call<{ id: number }>(`/paper/orders/${id}/cancel`, { method: "POST" }),
  journal: () => call<Journal>("/journal"),
  aiUsage: () => call<AiUsage>("/ai/usage"),
  aiNumberCheck: () => call<AiNumberCheck>("/ai/number-check"),
  journalPatterns: () => call<JournalPatterns>("/journal/patterns"),
  journalAdd: (body: JournalRequest) =>
    call<{
      id: number;
      ordine_simulato: number | null;
      in_attesa?: boolean;
      motivi?: string[];
      pronto_dal?: string;
    }>("/journal", { method: "POST", body: JSON.stringify(body) }),
  journalWaitConfirm: (id: number) =>
    call<{ id: number; ordine_simulato: number | null }>(`/journal/waits/${id}/confirm`, { method: "POST" }),
  journalWaitCancel: (id: number, nota: string) =>
    call<{ id: number }>(`/journal/waits/${id}/cancel`, { method: "POST", body: JSON.stringify({ nota }) }),
  journalReview: (id: number, mesi: number, nota: string) =>
    call<{ id: number }>(`/journal/${id}/review`, { method: "POST", body: JSON.stringify({ mesi, nota }) }),
  journalCorrection: (
    id: number,
    body: { tesi?: string; uscita?: string; nota: string; condizioni?: ThesisCondition[] | null },
  ) =>
    call<{ id: number }>(`/journal/${id}/correction`, { method: "POST", body: JSON.stringify(body) }),
  alerts: (giorni = 30) => call<Alerts>(`/alerts${q({ giorni })}`),
  operational: (asOf?: string) => call<Operational>(`/operational${q({ as_of: asOf })}`),
  setEntryPrice: (id: string, prezzo: number | null, nota = "") =>
    call<{ id: string; prezzo: number | null }>(`/instruments/${encodeURIComponent(id)}/entry-price`, {
      method: "PUT",
      body: JSON.stringify({ prezzo, nota }),
    }),
  buyCheck: (id: string, body: BuyCheckRequest) =>
    call<BuyCheck>(`/instruments/${encodeURIComponent(id)}/buy-check`, { method: "POST", body: JSON.stringify(body) }),
  buyChecks: (id: string) => call<BuyCheck[]>(`/instruments/${encodeURIComponent(id)}/buy-checks`),
  analyses: (calcRunId?: number) => call<Analysis[]>(`/analyst${q({ calc_run_id: calcRunId })}`),
  analysis: (id: number) => call<Analysis>(`/analyst/${id}`),
  analyze: (calcRunId: number, comparablesRunId?: number | null) =>
    call<Analysis>("/analyst", {
      method: "POST",
      body: JSON.stringify({ calc_run_id: calcRunId, comparables_run_id: comparablesRunId ?? null }),
    }),
  weeklyReports: () => call<WeeklyReports>("/weekly-reports"),
  regimes: () => call<Regimes>("/regimes"),
  marketBreadth: () => call<MarketBreadth>("/market-breadth"),
  riskPremium: () => call<RiskPremium>("/risk-premium"),
  centralBankLiquidity: () => call<CentralBankLiquidity>("/central-bank-liquidity"),
  earningsSeason: () => call<EarningsSeason>("/earnings-season"),
  recession: () => call<RecessionProbability>("/recession-probability"),
  crashPlan: () => call<CrashPlanView>("/crash-plan"),
  saveCrashPlan: (plan: CrashPlan) => call<CrashPlan>("/crash-plan", { method: "PUT", body: JSON.stringify(plan) }),
  ucits: () => call<UcitsResult>("/ucits"),
  ucitsList: () => call<{ criteri: string[]; etf: UcitsEtf[] }>("/ucits/elenco"),
  netDividends: () => call<NetDividends>("/dividends/net"),
  weeklyReportNow: () =>
    call<WeeklyReports & { preparato: boolean; nota_ai?: string }>("/weekly-reports", { method: "POST" }),
  taxPaper: (regime?: string) => call<PaperTax>(`/tax/paper${q({ regime })}`),
  taxCalculate: (regime: string, operazioni: TaxOperation[], zainetto: { year: number; amount_eur: number }[]) =>
    call<TaxCalc>("/tax/calculate", { method: "POST", body: JSON.stringify({ regime, operazioni, zainetto }) }),
  goalsPac: (body: Record<string, unknown>) =>
    call<PacResult>("/goals/pac", { method: "POST", body: JSON.stringify(body) }),
  yearEnd: () => call<YearEndReview>("/year-end"),
  goalsInflation: (pesi: Record<string, number>) =>
    call<PersonalInflation>("/goals/inflation", { method: "POST", body: JSON.stringify({ pesi }) }),
  goalsEmergency: (body: EmergencyRequest) =>
    call<EmergencyPlan>("/goals/emergency", { method: "POST", body: JSON.stringify(body) }),
  goalsSimulate: (body: Record<string, unknown>) =>
    call<GoalResult>("/goals/simulate", { method: "POST", body: JSON.stringify(body) }),
  modes: () => call<ModesOverview>("/modes"),
  modesSuggest: (p: InvestorProfile) =>
    call<ModeSuggestion>("/modes/suggest", { method: "POST", body: JSON.stringify(p) }),
  modesSave: (s: Omit<SavedModes, "aggiornato">) =>
    call<SavedModes>("/modes/profile", { method: "PUT", body: JSON.stringify(s) }),
  modesPlan: () => call<ModePlan>("/modes/plan"),
  arena: (anni?: number) => call<ArenaResult>(`/arena${q({ anni })}`),
  masters: () => call<MastersOverview>("/masters"),
  strategyLibrary: () => call<StrategyLibrary>("/strategies"),
  strategy: (id: string) => call<StrategyDetail>(`/strategies/${encodeURIComponent(id)}`),
};
