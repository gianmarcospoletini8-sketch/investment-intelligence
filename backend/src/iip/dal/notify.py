"""Invio del messaggio di salute (ADR 0020).

Sta nel DAL perche' il DAL resta l'unico punto della piattaforma che usa la rete.

Canale: un bot Telegram personale (gratuito). Il token del bot e l'id della chat stanno solo
nel file ``.env`` (``IIP_TELEGRAM_BOT_TOKEN``, ``IIP_TELEGRAM_CHAT_ID``). Senza, il messaggio
finisce solo nel log del worker.

Un invio fallito non deve mai fermare gli aggiornamenti: l'errore viene restituito e scritto
nel log, senza il token (che sta nell'URL e non va mai stampato).
"""

from __future__ import annotations

import httpx

TELEGRAM_API = "https://api.telegram.org"
MAX_TELEGRAM_CHARS = 4000  # limite di Telegram: 4096 caratteri per messaggio


class NotifyError(Exception):
    pass


def send_telegram(token: str, chat_id: str, text: str, client: httpx.Client | None = None) -> None:
    if not token or not chat_id:
        raise NotifyError(
            "bot Telegram non configurato (IIP_TELEGRAM_BOT_TOKEN, IIP_TELEGRAM_CHAT_ID)"
        )
    if len(text) > MAX_TELEGRAM_CHARS:
        text = text[: MAX_TELEGRAM_CHARS - 4] + "\n..."
    own = client is None
    c = client or httpx.Client(timeout=20)
    try:
        resp = c.post(
            f"{TELEGRAM_API}/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
        )
    except httpx.HTTPError as exc:
        # Il messaggio di httpx puo' contenere l'URL, quindi il token: si riporta solo il tipo.
        raise NotifyError(f"Telegram non raggiungibile ({type(exc).__name__})") from None
    finally:
        if own:
            c.close()
    if resp.status_code != 200:
        try:
            desc = str(resp.json().get("description", ""))
        except ValueError:
            desc = ""
        raise NotifyError(f"Telegram ha risposto {resp.status_code}: {desc[:200]}")


def telegram_updates_chat_ids(token: str, client: httpx.Client | None = None) -> list[str]:
    """Id delle chat che hanno scritto al bot: serve una volta, per trovare il proprio."""
    own = client is None
    c = client or httpx.Client(timeout=20)
    try:
        resp = c.get(f"{TELEGRAM_API}/bot{token}/getUpdates")
    except httpx.HTTPError as exc:
        raise NotifyError(f"Telegram non raggiungibile ({type(exc).__name__})") from None
    finally:
        if own:
            c.close()
    if resp.status_code != 200:
        raise NotifyError(f"Telegram ha risposto {resp.status_code}: token sbagliato?")
    ids: list[str] = []
    for upd in resp.json().get("result", []):
        chat = (upd.get("message") or {}).get("chat") or {}
        if "id" in chat and str(chat["id"]) not in ids:
            ids.append(str(chat["id"]))
    return ids
