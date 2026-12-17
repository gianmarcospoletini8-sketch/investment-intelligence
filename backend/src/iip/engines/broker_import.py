"""Import delle operazioni da un file CSV del broker (ADR 0121).

Funzioni pure: leggono il testo del file, riconoscono il formato, ricavano le operazioni,
calcolano le posizioni con il costo medio ponderato (il metodo del fisco italiano) e le
collegano agli strumenti noti per ISIN o simbolo. Nessun dato inventato: una riga che non si
capisce viene scartata con il motivo; uno strumento che la piattaforma non conosce resta
"non riconosciuto".

Formati:
- ``generico``: colonne data, tipo (acquisto/vendita, buy/sell), isin e/o ticker, quantita,
  prezzo, valuta, commissioni (facoltativa). Separatore ``;`` o ``,``; decimali con virgola
  o punto; date AAAA-MM-GG o GG/MM/AAAA.
- ``degiro``: esportazione "Transazioni" di Degiro (intestazioni in italiano o inglese,
  date GG-MM-AAAA, quantita negativa = vendita, valuta nella colonna dopo il prezzo).
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

MAX_ROWS = 20_000
QTY_EPS = 1e-9


@dataclass(frozen=True)
class Trade:
    day: date
    isin: str | None
    ticker: str | None
    name: str | None
    quantity: float  # > 0 acquisto, < 0 vendita
    price: float
    currency: str
    fees: float  # sempre >= 0, nella valuta indicata dal file


def parse_number(text: str) -> float:
    """'1.234,56' / '1,234.56' / '1234,5' / '-3' -> float; ValueError se non e' un numero."""
    t = text.strip().replace("\u00a0", "").replace(" ", "")
    if not t:
        raise ValueError("vuoto")
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    return float(t)


def parse_day(text: str) -> date:
    t = text.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(t, fmt).date()  # noqa: DTZ007 - solo la data
        except ValueError:
            continue
    raise ValueError(f"data non riconosciuta: {t!r}")


def _norm(h: str) -> str:
    h = h.strip().lower().replace("à", "a")
    return re.sub(r"[^a-z0-9]+", "_", h).strip("_")


def _rows(text: str) -> list[list[str]]:
    sample = text[:4096]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=delimiter)
    return [r for r in reader if any(c.strip() for c in r)]


DEGIRO_KEYS = {"prodotto", "product"}
GENERIC_KEYS = {"quantita", "quantity"}


def detect(header: list[str]) -> str | None:
    keys = {_norm(h) for h in header}
    if keys & DEGIRO_KEYS and "isin" in keys:
        return "degiro"
    if keys & GENERIC_KEYS and keys & {"prezzo", "price"} and keys & {"isin", "ticker"}:
        return "generico"
    return None


def _col(header: list[str], *names: str) -> int | None:
    keys = [_norm(h) for h in header]
    for n in names:
        if n in keys:
            return keys.index(n)
    return None


def _cell(row: list[str], i: int | None) -> str:
    return row[i].strip() if i is not None and i < len(row) else ""


SELL_WORDS = {"vendita", "sell", "v", "s"}
BUY_WORDS = {"acquisto", "buy", "a", "b"}


def _generic(header: list[str], rows: list[list[str]]) -> tuple[list[Trade], list[dict[str, Any]]]:
    c_day = _col(header, "data", "date")
    c_kind = _col(header, "tipo", "type", "side")
    c_isin = _col(header, "isin")
    c_tick = _col(header, "ticker", "simbolo", "symbol")
    c_name = _col(header, "nome", "name", "prodotto")
    c_qty = _col(header, "quantita", "quantity")
    c_price = _col(header, "prezzo", "price")
    c_ccy = _col(header, "valuta", "currency")
    c_fee = _col(header, "commissioni", "fees", "costi")
    trades: list[Trade] = []
    skipped: list[dict[str, Any]] = []
    for n, row in enumerate(rows, start=2):
        try:
            qty = abs(parse_number(_cell(row, c_qty)))
            kind = _cell(row, c_kind).lower()
            if kind in SELL_WORDS:
                qty = -qty
            elif kind and kind not in BUY_WORDS:
                raise ValueError(f"tipo non riconosciuto: {kind!r}")
            elif not kind and parse_number(_cell(row, c_qty)) < 0:
                qty = -qty
            fee = _cell(row, c_fee)
            trades.append(
                Trade(
                    day=parse_day(_cell(row, c_day)),
                    isin=_cell(row, c_isin).upper() or None,
                    ticker=_cell(row, c_tick).upper() or None,
                    name=_cell(row, c_name) or None,
                    quantity=qty,
                    price=parse_number(_cell(row, c_price)),
                    currency=(_cell(row, c_ccy) or "EUR").upper(),
                    fees=abs(parse_number(fee)) if fee else 0.0,
                )
            )
        except (ValueError, IndexError) as exc:
            skipped.append({"riga": n, "motivo": str(exc)})
    return trades, skipped


def _degiro(header: list[str], rows: list[list[str]]) -> tuple[list[Trade], list[dict[str, Any]]]:
    c_day = _col(header, "data", "date")
    c_name = _col(header, "prodotto", "product")
    c_isin = _col(header, "isin")
    c_qty = _col(header, "quantita", "quantity")
    c_price = _col(header, "quotazione", "prezzo", "price")
    c_fee = _col(
        header,
        "costi_di_transazione_e_o_costi_di_terze_parti",
        "transaction_and_or_third_party_fees",
        "costi_di_transazione",
        "transaction_costs",
    )
    trades: list[Trade] = []
    skipped: list[dict[str, Any]] = []
    for n, row in enumerate(rows, start=2):
        try:
            fee = _cell(row, c_fee)
            trades.append(
                Trade(
                    day=parse_day(_cell(row, c_day)),
                    isin=_cell(row, c_isin).upper() or None,
                    ticker=None,
                    name=_cell(row, c_name) or None,
                    quantity=parse_number(_cell(row, c_qty)),
                    price=parse_number(_cell(row, c_price)),
                    # la valuta del prezzo sta nella colonna senza nome subito dopo
                    currency=(
                        _cell(row, None if c_price is None else c_price + 1) or "EUR"
                    ).upper(),
                    fees=abs(parse_number(fee)) if fee else 0.0,
                )
            )
        except (ValueError, IndexError) as exc:
            skipped.append({"riga": n, "motivo": str(exc)})
    return trades, skipped


def parse(text: str) -> tuple[str, list[Trade], list[dict[str, Any]]]:
    """Formato riconosciuto, operazioni e righe scartate; ValueError se il file non e' leggibile."""
    rows = _rows(text)
    if len(rows) < 2:
        raise ValueError("il file non ha righe di operazioni")
    if len(rows) > MAX_ROWS + 1:
        raise ValueError(f"al massimo {MAX_ROWS} righe")
    header, body = rows[0], rows[1:]
    fmt = detect(header)
    if fmt is None:
        raise ValueError(
            "formato non riconosciuto: servono le colonne data, isin o ticker, quantita, prezzo "
            "(oppure l'esportazione Transazioni di Degiro)"
        )
    trades, skipped = (_degiro if fmt == "degiro" else _generic)(header, body)
    bad = [t for t in trades if t.quantity == 0 or t.price <= 0]
    for t in bad:
        skipped.append({"riga": None, "motivo": f"quantita' zero o prezzo non positivo ({t.day})"})
    return fmt, [t for t in trades if t not in bad], skipped


def positions(trades: list[Trade]) -> list[dict[str, Any]]:
    """Posizioni per strumento con il costo medio ponderato (commissioni d'acquisto nel costo;
    una vendita non cambia il costo medio e realizza la differenza meno le sue commissioni).
    Le operazioni si leggono in ordine di data."""
    book: dict[str, dict[str, Any]] = {}
    for t in sorted(trades, key=lambda x: x.day):
        key = t.isin or t.ticker or (t.name or "?")
        p = book.setdefault(
            key,
            {
                "chiave": key,
                "isin": t.isin,
                "ticker": t.ticker,
                "nome": t.name,
                "valuta": t.currency,
                "quantita": 0.0,
                "costo_totale": 0.0,
                "realizzato": 0.0,
                "operazioni": 0,
                "prima": t.day,
                "ultima": t.day,
                "avvisi": [],
            },
        )
        p["operazioni"] += 1
        p["ultima"] = t.day
        if t.currency != p["valuta"]:
            p["avvisi"].append(
                f"valute diverse ({p['valuta']}, {t.currency}): costo non affidabile"
            )
        if t.quantity > 0:
            p["quantita"] += t.quantity
            p["costo_totale"] += t.quantity * t.price + t.fees
        else:
            sold = -t.quantity
            if sold > p["quantita"] + QTY_EPS:
                p["avvisi"].append(f"{t.day}: venduti {sold:g} ma in carico {p['quantita']:g}")
                sold = p["quantita"]
            avg = p["costo_totale"] / p["quantita"] if p["quantita"] > QTY_EPS else 0.0
            p["realizzato"] += sold * (t.price - avg) - t.fees
            p["quantita"] -= sold
            p["costo_totale"] -= sold * avg
        if p["quantita"] <= QTY_EPS:
            p["quantita"] = 0.0
            p["costo_totale"] = 0.0
    out = []
    for p in book.values():
        q = p["quantita"]
        out.append(
            {
                **p,
                "costo_medio": p["costo_totale"] / q if q > 0 else None,
                "prima": p["prima"].isoformat(),
                "ultima": p["ultima"].isoformat(),
                "aperta": q > 0,
            }
        )
    return sorted(out, key=lambda x: (not x["aperta"], x["chiave"]))


def match(pos: dict[str, Any], known: list[dict[str, Any]]) -> str | None:
    """Id dello strumento noto: per ISIN, poi per ticker uguale all'id o a un simbolo."""
    if pos.get("isin"):
        hit = next((k["id"] for k in known if k.get("isin") == pos["isin"]), None)
        if hit:
            return str(hit)
    tick = pos.get("ticker")
    if tick:
        for k in known:
            if k["id"] == tick or tick in (k.get("simboli") or []):
                return str(k["id"])
    return None
