"""Configurazione da variabili d'ambiente (prefisso IIP_). Nessun segreto nel codice."""

from __future__ import annotations

from datetime import date

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from iip.dal.contracts import Domain

# Ordine di preferenza delle fonti per dominio: la prima e' la primaria, le altre di riserva.
# yfinance e' sempre ultima: fonte non ufficiale, usata come verifica.
DEFAULT_ROUTING: dict[Domain, list[str]] = {
    Domain.FUNDAMENTALS_US: ["sec_edgar"],
    Domain.FUNDAMENTALS_EU: ["xbrl_filings"],
    Domain.PRICES_US: ["tiingo", "stooq", "yfinance"],
    Domain.PRICES_EU: ["stooq", "yfinance", "eodhd"],
    Domain.MACRO_US: ["fred"],
    Domain.MACRO_EU: ["ecb_yc"],
    Domain.FX: ["ecb_exr"],
    Domain.REFERENCE_EU: ["esma_firds"],
    Domain.REFERENCE_US: ["sec_listings"],
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="IIP_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://iip:iip@localhost:5432/iip"
    sec_user_agent: str = ""
    fred_api_key: str = ""
    tiingo_token: str = ""
    stooq_api_key: str = ""
    # EODHD (piano gratuito): seconda fonte per i prezzi europei.
    eodhd_api_key: str = ""
    # Finnhub (piano gratuito): notizie dei titoli USA, circa un anno di storico (ADR 0035).
    finnhub_api_key: str = ""
    # Notizie per titolo ogni notte (SEC 8-K/6-K, Finnhub, Yahoo): false = spente.
    news_enabled: bool = True
    # Nome del parametro della chiave Stooq: da verificare al primo avvio reale.
    stooq_key_param: str = "apikey"
    # Tipo di rettifica dei prezzi Stooq: 'unknown' finche' `iip check-sources` non lo verifica.
    stooq_adjustment: str = "unknown"
    # Anni di storico scaricati la prima volta per prezzi, cambi e tassi (poi solo i giorni nuovi).
    # 17 = la taratura piu' lunga con l'universo storico (16 anni) piu' l'anno prima per
    # l'andamento a 12 mesi: con 10 anni cambi BCE, liquidita' e ETF della watchlist (SPY...)
    # mancavano nei primi 6 anni della taratura a 16 anni.
    history_years: int = 17
    watchlist_path: str = "config/watchlist.json"
    backup_dir: str = "/backups"
    # Seconda cartella per una copia dei backup cifrati (es. OneDrive); vuoto = nessuna copia.
    backup_copy_dir: str = ""
    # Cartella di pg_dump/pg_restore della stessa versione del server; vuoto = PATH.
    pg_bin_dir: str = ""
    backup_passphrase_file: str = "/run/secrets/backup_passphrase"  # noqa: S105 - percorso
    # Messaggio di salute dopo ogni aggiornamento (ADR 0020): bot Telegram personale.
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    # 'sempre' = un messaggio dopo ogni aggiornamento; 'problemi' = solo se qualcosa non va.
    notify_mode: str = "sempre"
    # Avvisi notturni sulle schede e sulle correlazioni (ADR 0027), sullo stesso bot.
    alerts_enabled: bool = True
    # Premio per il rischio azionario usato nel WACC: e' un'ipotesi, modificabile.
    equity_risk_premium: float = 0.05
    # Watchlist operativa (ADR 0026): capitale di riferimento, rischio accettato per
    # posizione (perdita in un anno brutto) e tetti di portafoglio.
    decision_capital_eur: float = 10_000.0
    decision_risk_per_position: float = 0.02
    decision_max_stock: float = 0.10
    decision_max_sector: float = 0.30
    # Portafoglio simulato in avanti (ADR 0028): capitale iniziale e benchmark in euro.
    paper_capital_eur: float = 10_000.0
    # Periodo di riflessione (ADR 0060): un "compro" fuori piano nel diario resta in attesa
    # per queste ore prima di poter diventare decisione. 0 lo spegne.
    cooling_off_hours: int = 48
    paper_benchmark: dict[str, float] = Field(default_factory=lambda: {"SPY": 0.6, "EXSA": 0.4})
    # Avviso se il VaR giornaliero 97,5% del portafoglio simulato supera questa quota.
    alert_var_threshold: float = 0.02
    # AI Research Analyst (Fase 2). La chiave sta solo nel file .env, mai nel codice.
    anthropic_api_key: str = ""
    # Data di scadenza della chiave, se la Console ne mostra una (ADR 0087): avvisi da 30
    # giorni prima nella home e su Telegram. Vuota = nessun avviso.
    ai_key_expires: date | None = None
    ai_model: str = "claude-opus-5-5"
    ai_effort: str = "medium"
    ai_max_tokens: int = 16000
    # Limite di spesa mensile per l'API di Claude, in dollari: oltre, l'analisi non parte.
    # 16 $ dal piano a 15 EUR al mese approvato l'8 dicembre 2026 (Fase 5.5, ADR 0029).
    ai_monthly_budget_usd: float = 16.0
    # Riduzione automatica (ADR 0057): oltre questa quota del limite i lavori di routine
    # (commenti in blocco, report settimanale) usano il modello di un gradino piu' economico.
    # 1 o piu' la spegne. Le richieste fatte con un pulsante non cambiano modello.
    ai_downgrade_share: float = 0.80
    # AI per le decisioni (Fase 5.5, ADR 0029): modello per compito.
    ai_model_routine: str = "claude-sonnet-5-5"  # commenti, avvocato del diavolo
    ai_model_deep: str = "claude-opus-5-5"  # avvocato del diavolo approfondito
    ai_comment_effort: str = "medium"
    ai_comment_max_tokens: int = 6000  # ragionamento compreso
    ai_devil_max_tokens: int = 8000
    # Commento settimanale in blocco delle schede cambiate, il venerdi' notte.
    ai_weekly_comments: bool = True
    # Ogni quanti giorni (il venerdi') si commentano le schede cambiate: 14 dalla decisione
    # del 12 dicembre 2026, per restare nel limite di 16 $ (ADR 0037).
    ai_comment_every_days: int = 14
    # Report settimanale (Fase 5.6, ADR 0037): il sabato mattina su Telegram, con il
    # commento di Claude (Sonnet, in blocco) se la chiave c'e'.
    weekly_report_enabled: bool = True
    # Fiscalita' italiana (ADR 0039): regime del conto (amministrato o dichiarativo) e
    # minusvalenze gia' nello zainetto, es. {"2023": 1200.5} (anno di realizzo: importo).
    tax_regime: str = "amministrato"
    # dividendi USA: modulo W-8BEN consegnato alla banca (ritenuta 15% invece di 30%)
    tax_w8ben: bool = True
    # Dati di Shiller per il CAPE (ADR 0041): indirizzo del file, se viene spostato.
    shiller_url: str = "http://www.econ.yale.edu/~shiller/data/ie_data.xls"
    tax_carry_eur: dict[str, float] = Field(default_factory=dict)
    ai_model_report: str = "claude-sonnet-5-5"
    # Classificazione AI delle notizie delle testate (ADR 0038): ogni notte, in blocco, solo
    # le notizie degli ultimi giorni (mai l'archivio), al massimo N storie per titolo, con un
    # tetto di spesa mensile proprio dentro il limite generale.
    news_ai_enabled: bool = True
    ai_model_news: str = "claude-haiku-5-5"
    news_ai_per_stock: int = 20
    news_ai_lookback_days: int = 3
    news_ai_monthly_cap_usd: float = 2.0
    routing: dict[Domain, list[str]] = Field(default_factory=lambda: dict(DEFAULT_ROUTING))
