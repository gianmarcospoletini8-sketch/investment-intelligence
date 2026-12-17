"""Guida al primo avvio (ADR 0099): quali passi di configurazione sono fatti e cosa manca,
con istruzioni passo passo per Windows.

Funzione pura: riceve lo stato gia' letto (impostazioni, ultimo aggiornamento dei prezzi,
profilo) e restituisce l'elenco dei passi. Nessuna chiave o segreto esce da qui: si dice solo
se c'e' o no.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

STALE_DAYS = 4  # come il controllo di salute dei prezzi

ENV_HOW = (
    "Apri la cartella del progetto, fai clic destro sul file .env > Apri con > Blocco note, "
    "aggiungi la riga indicata, salva, poi in PowerShell nella cartella esegui .\\aggiorna.bat."
)


@dataclass(frozen=True)
class SetupFacts:
    today: date
    sec_user_agent: bool
    tiingo: bool
    eodhd: bool
    fred: bool
    finnhub: bool
    telegram: bool
    ai_key: bool
    ai_key_expires: bool
    backup_copy: bool
    last_prices_ok: date | None
    instruments: int
    profile: bool


def _step(
    key: str,
    title: str,
    done: bool,
    required: bool,
    why: str,
    how: str,
    link: str | None = None,
) -> dict[str, Any]:
    return {
        "chiave": key,
        "titolo": title,
        "fatto": done,
        "obbligatorio": required,
        "perche": why,
        "come": None if done else how,
        "link": link,
    }


def steps(f: SetupFacts) -> list[dict[str, Any]]:
    fresh = f.last_prices_ok is not None and (f.today - f.last_prices_ok).days <= STALE_DAYS
    if f.last_prices_ok is None:
        prices_how = (
            "In PowerShell nella cartella del progetto esegui: "
            "docker compose run --rm worker iip run-jobs (la prima volta puo' durare un'ora)."
        )
    else:
        prices_how = (
            f"Ultimo aggiornamento riuscito il {f.last_prices_ok.isoformat()}. Controlla che "
            "Docker Desktop sia acceso la sera (aggiornamento alle 23:00) oppure esegui: "
            "docker compose run --rm worker iip run-jobs."
        )
    return [
        _step(
            "sec",
            "Nome ed email per la SEC",
            f.sec_user_agent,
            True,
            "Senza, non si scaricano i bilanci ufficiali delle societa' USA.",
            f'{ENV_HOW} Riga: IIP_SEC_USER_AGENT="Nome Cognome tua@email.it"',
        ),
        _step(
            "watchlist",
            "Almeno un titolo seguito",
            f.instruments > 0,
            True,
            "La watchlist decide cosa si aggiorna ogni notte.",
            "Nella pagina Titoli premi la stella accanto a un titolo o un ETF.",
            "/",
        ),
        _step(
            "primi_dati",
            "Primo aggiornamento dei dati",
            fresh,
            True,
            "Prezzi e bilanci arrivano con l'aggiornamento notturno.",
            prices_how,
        ),
        _step(
            "profilo",
            "Le cinque domande del profilo",
            f.profile,
            False,
            "Servono per la modalita' guidata consigliata e il piano del mese.",
            "Apri Inizia qui e rispondi alle cinque domande.",
            "/inizia",
        ),
        _step(
            "tiingo",
            "Chiave Tiingo (gratuita)",
            f.tiingo,
            False,
            "Seconda fonte dei prezzi USA: conferma quelli di Yahoo.",
            "Registrati su https://www.tiingo.com, copia la chiave dalla pagina API. "
            f"{ENV_HOW} Riga: IIP_TIINGO_TOKEN=la-tua-chiave",
        ),
        _step(
            "eodhd",
            "Chiave EODHD (gratuita)",
            f.eodhd,
            False,
            "Conferma i prezzi europei (ultimo anno).",
            "Registrati su https://eodhd.com, copia 'API Token' dal profilo. "
            f"{ENV_HOW} Riga: IIP_EODHD_API_KEY=la-tua-chiave",
        ),
        _step(
            "fred",
            "Chiave FRED (gratuita)",
            f.fred,
            False,
            "Dati macro USA: tassi, inflazione, salute del mercato.",
            "Chiedila su https://fred.stlouisfed.org/docs/api/api_key.html. "
            f"{ENV_HOW} Riga: IIP_FRED_API_KEY=la-tua-chiave",
        ),
        _step(
            "finnhub",
            "Chiave Finnhub (gratuita)",
            f.finnhub,
            False,
            "Notizie dei titoli USA e date dei risultati.",
            "Registrati su https://finnhub.io, copia 'API Key' dalla dashboard. "
            f"{ENV_HOW} Riga: IIP_FINNHUB_API_KEY=la-tua-chiave",
        ),
        _step(
            "telegram",
            "Avvisi su Telegram",
            f.telegram,
            False,
            "Ti avvisa se l'aggiornamento notturno non va e quando scatta un segnale.",
            "Crea un bot con @BotFather su Telegram e copia il token. "
            f"{ENV_HOW} Riga: IIP_TELEGRAM_BOT_TOKEN=il-token. Poi scrivi un messaggio al bot "
            "ed esegui: docker compose run --rm worker iip telegram-chat-id, e aggiungi la riga "
            "IIP_TELEGRAM_CHAT_ID che compare.",
        ),
        _step(
            "ai",
            "Chiave Claude per l'analista AI",
            f.ai_key,
            False,
            "Commenti, avvocato del diavolo, report settimanale (tetto di spesa mensile).",
            "Crea una chiave su https://console.anthropic.com. "
            f"{ENV_HOW} Riga: IIP_ANTHROPIC_API_KEY=la-tua-chiave",
        ),
        _step(
            "ai_scadenza",
            "Data di scadenza della chiave Claude",
            f.ai_key_expires or not f.ai_key,
            False,
            "Ricevi un avviso 30, 14, 7, 3 e 1 giorni prima che la chiave scada.",
            f"{ENV_HOW} Riga: IIP_AI_KEY_EXPIRES=AAAA-MM-GG (la data indicata nella console).",
        ),
        _step(
            "backup_copia",
            "Copia dei backup fuori dal disco",
            f.backup_copy,
            False,
            "Se il disco si rompe, i backup restano in un'altra cartella (es. OneDrive).",
            f"{ENV_HOW} Riga: IIP_BACKUP_COPIA=C:\\Users\\<tuo-nome>\\OneDrive\\Backup-IIP",
        ),
    ]


def summary(items: list[dict[str, Any]]) -> dict[str, Any]:
    required = [s for s in items if s["obbligatorio"]]
    return {
        "fatti": sum(1 for s in items if s["fatto"]),
        "totale": len(items),
        "pronto": all(s["fatto"] for s in required),
        "mancano_obbligatori": [s["chiave"] for s in required if not s["fatto"]],
    }
