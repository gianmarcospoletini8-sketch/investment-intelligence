"""Portafoglio simulato in avanti e diario delle decisioni, dal database (ADR 0028).

- Il portafoglio simulato si ricostruisce ogni volta dagli ordini salvati
  (``paper_order``) e dai prezzi noti alla data, con ``engines.paper.ledger``: nessun
  risultato salvato che possa divergere dai dati.
- Il diario (``journal_entry``) registra decisioni, revisioni e correzioni; le revisioni a
  3, 6 e 12 mesi confrontano il titolo con il benchmark in euro (``engines.paper.journal``).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from iip.analysis.decision import DISCLAIMER, latest_cards
from iip.analysis.series import load_series
from iip.config import Settings
from iip.core.watchlist import Watchlist
from iip.db.repository import Repository
from iip.db.schema import JournalEntryRow, PaperOrderRow
from iip.engines.paper import behaviour, cooling
from iip.engines.paper import thesis as thesis_rules
from iip.engines.paper.journal import ACTION_LABELS, HORIZONS, Action, review
from iip.engines.paper.ledger import (
    MODEL_VERSION,
    Bar,
    FxTable,
    InstrumentPrices,
    LedgerResult,
    Order,
    Side,
    portfolio_var,
    run_ledger,
)
from iip.engines.series.returns import ReturnKind

ROME = ZoneInfo("Europe/Rome")
PRICE_YEARS = 3
FX_DAYS = 366 * PRICE_YEARS + 30

PAPER_NOTE = (
    "Portafoglio simulato: ordini eseguiti all'apertura della seduta successiva con i costi "
    "del backtest, dividendi reinvestiti lordi, prima delle imposte. Non e' un conto reale."
)


def local_day(t: datetime) -> date:
    return t.astimezone(ROME).date()


def _instrument_prices(
    repo: Repository, wl: Watchlist, iid: str, as_of: datetime
) -> InstrumentPrices | None:
    item = wl.instrument(iid)
    if item is None:
        return None
    try:
        series, _ = load_series(repo, iid, list(item.sources), as_of, PRICE_YEARS)
    except ValueError:
        return None
    levels = dict(series.levels(ReturnKind.TOTAL))
    end = as_of.date()
    raw = repo.bars_as_of(iid, end - timedelta(days=366 * PRICE_YEARS + 7), end, as_of)
    by_day = {b.trade_date: b for b in raw.get(series.source_id, [])}
    bars = []
    for p in series.points:
        lv = levels.get(p.trade_date)
        if lv is None or p.close <= 0:
            continue
        b = by_day.get(p.trade_date)
        ratio = lv / p.close
        open_tr = float(b.open) * ratio if b is not None and b.open is not None else None
        traded = float(b.close) * float(b.volume) if b is not None and b.volume else None
        bars.append(
            Bar(
                day=p.trade_date,
                open_tr=open_tr,
                close_tr=lv,
                close_raw=p.close,
                traded_value=traded,
            )  # fmt: skip
        )
    country = item.isin[:2] if item.isin else None
    return InstrumentPrices(id=iid, currency=series.currency, isin_country=country,
                            bars=tuple(bars))  # fmt: skip


def _fx(repo: Repository, currencies: set[str], as_of: datetime) -> FxTable:
    rates: dict[str, list[tuple[date, float]]] = {}
    since = as_of.date() - timedelta(days=FX_DAYS)
    for ccy in currencies - {"EUR"}:
        facts = repo.subject_facts_as_of(f"FX:EUR/{ccy}", ["ecb_reference_rate"], as_of)
        rates[ccy] = [(f.period.end, 1 / float(f.value)) for f in facts if f.period.end >= since]
    return FxTable(rates)


class Market:
    """Prezzi e cambi caricati una volta per una richiesta."""

    def __init__(self, repo: Repository, wl: Watchlist, ids: set[str], as_of: datetime):
        self.prices: dict[str, InstrumentPrices] = {}
        for iid in sorted(ids):
            p = _instrument_prices(repo, wl, iid, as_of)
            if p is not None:
                self.prices[iid] = p
        self.fx = _fx(repo, {p.currency for p in self.prices.values()}, as_of)

    def level_eur(self, iid: str, day: date) -> float | None:
        p = self.prices.get(iid)
        if p is None:
            return None
        bar = None
        for b in p.bars:
            if b.day > day:
                break
            bar = b
        k = self.fx.on(p.currency, day) if bar else None
        return bar.close_tr * k if bar is not None and k is not None else None

    def ret(self, iid: str, start: date, end: date) -> float | None:
        a, b = self.level_eur(iid, start), self.level_eur(iid, end)
        return b / a - 1 if a and b else None

    def bench_ret(self, weights: Mapping[str, float], start: date, end: date) -> float | None:
        parts = [(w, self.ret(i, start, end)) for i, w in weights.items()]
        if any(r is None for _, r in parts):
            return None
        return sum(w * (r or 0.0) for w, r in parts)


def _order(r: PaperOrderRow) -> Order:
    return Order(
        id=r.id,
        decided=r.decided,
        instrument=r.instrument,
        side=Side(r.side),
        amount_eur=float(r.amount_eur) if r.amount_eur is not None else None,
        sell_all=r.sell_all,
        target_id=r.target_id,
    )


def ledger(
    repo: Repository, wl: Watchlist, as_of: datetime, settings: Settings
) -> tuple[LedgerResult, Market, list[PaperOrderRow]]:
    rows = repo.paper_orders()
    ids = {r.instrument for r in rows} | set(settings.paper_benchmark)
    market = Market(repo, wl, ids, as_of)
    res = run_ledger(
        settings.paper_capital_eur,
        [_order(r) for r in rows],
        market.prices,
        market.fx,
        as_of.date(),
        settings.paper_benchmark,
    )
    return res, market, rows


def paper_state(
    repo: Repository, wl: Watchlist, as_of: datetime, settings: Settings
) -> dict[str, Any]:
    res, market, rows = ledger(repo, wl, as_of, settings)
    notes = {r.id: r.note for r in rows}
    weights = {p.instrument: p.weight for p in res.positions}
    var = portfolio_var(weights, market.prices, market.fx, as_of.date())
    out = res.model_dump(mode="json")
    for t in out["trades"]:
        t["nota_ordine"] = notes.get(t["order_id"], "")
    sectors: dict[str, float] = {}
    for p in res.positions:
        item = wl.instrument(p.instrument)
        key = (item.sector if item else None) or "senza settore"
        sectors[key] = sectors.get(key, 0.0) + p.weight
    out.update(
        {
            "as_of": as_of.isoformat(),
            "benchmark_pesi": settings.paper_benchmark,
            "rischio": var.model_dump() if var else None,
            "soglia_var": settings.alert_var_threshold,
            "settori": sectors,
            "avvertenza": PAPER_NOTE,
        }
    )
    return out


def holdings_eur(
    repo: Repository, wl: Watchlist, as_of: datetime, settings: Settings
) -> tuple[dict[str, float], dict[str, float]]:
    """Valore in euro delle posizioni simulate per titolo e per settore."""
    if not repo.paper_orders():
        return {}, {}
    res, _, _ = ledger(repo, wl, as_of, settings)
    by_stock: dict[str, float] = {}
    by_sector: dict[str, float] = {}
    for p in res.positions:
        by_stock[p.instrument] = p.value_eur
        item = wl.instrument(p.instrument)
        if item is not None and item.sector:
            by_sector[item.sector] = by_sector.get(item.sector, 0.0) + p.value_eur
    return by_stock, by_sector


def place_order(
    repo: Repository,
    wl: Watchlist,
    instrument: str,
    side: str,
    now: Callable[[], datetime],
    amount_eur: float | None = None,
    sell_all: bool = False,
    note: str = "",
) -> int:
    """Nuovo ordine simulato (compra o vendi): si esegue alla seduta successiva."""
    if wl.instrument(instrument) is None:
        raise ValueError(f"titolo non presente nella watchlist: {instrument}")
    s = Side(side)
    if s is Side.CANCEL:
        raise ValueError("per annullare usa l'annullamento dell'ordine")
    if s is Side.BUY and (amount_eur is None or amount_eur <= 0):
        raise ValueError("un acquisto richiede un importo in euro positivo")
    if s is Side.SELL and not sell_all and (amount_eur is None or amount_eur <= 0):
        raise ValueError("una vendita richiede un importo positivo oppure 'tutto'")
    t = now()
    return repo.save_paper_order(
        PaperOrderRow(
            created_at=t,
            decided=local_day(t),
            instrument=instrument,
            side=s.value,
            amount_eur=Decimal(str(amount_eur)) if amount_eur is not None else None,
            sell_all=sell_all and s is Side.SELL,
            note=note.strip(),
        )
    )


def cancel_order(
    repo: Repository,
    wl: Watchlist,
    order_id: int,
    as_of: datetime,
    settings: Settings,
    now: Callable[[], datetime],
) -> int:
    """Annulla un ordine ancora in attesa (registrando un ordine 'annulla')."""
    rows = {r.id: r for r in repo.paper_orders()}
    target = rows.get(order_id)
    if target is None or target.side == Side.CANCEL.value:
        raise ValueError(f"ordine {order_id} non trovato")
    res, _, _ = ledger(repo, wl, as_of, settings)
    status = next((t.status for t in res.trades if t.order_id == order_id), None)
    if status != "in_attesa":
        raise ValueError(f"ordine {order_id} non annullabile: stato {status}")
    t = now()
    return repo.save_paper_order(
        PaperOrderRow(
            created_at=t,
            decided=local_day(t),
            instrument=target.instrument,
            side=Side.CANCEL.value,
            target_id=order_id,
        )  # fmt: skip
    )


# --- diario ---------------------------------------------------------------------------------


def add_decision(
    repo: Repository,
    wl: Watchlist,
    instrument: str,
    action: str,
    now: Callable[[], datetime],
    thesis: str = "",
    exit_condition: str = "",
    note: str = "",
    buy_check_id: int | None = None,
    paper_amount_eur: float | None = None,
    paper_sell_all: bool = False,
    conditions: list[dict[str, Any]] | None = None,
    cooling_hours: int = 0,
    parent_id: int | None = None,
) -> dict[str, Any]:
    """Registra una decisione con il prezzo e la scheda del momento; se richiesto, anche
    l'ordine nel portafoglio simulato e le condizioni misurabili della tesi (ADR 0053).

    Un acquisto fuori piano resta in attesa per ``cooling_hours`` (ADR 0060) e diventa
    decisione solo con ``confirm_wait``; ``parent_id`` e' l'attesa confermata."""
    if wl.instrument(instrument) is None:
        raise ValueError(f"titolo non presente nella watchlist: {instrument}")
    act = Action(action)
    conds = _conditions_json(conditions)
    t = now()
    card = next((c for c in latest_cards(repo, t)["schede"] if c["id"] == instrument), None)
    reasons = cooling.off_plan_reasons(card) if act is Action.BUY else []
    if reasons and cooling_hours > 0 and parent_id is None:
        return _hold(repo, instrument, t, card, reasons, cooling_hours, thesis, exit_condition,
                     note, buy_check_id, paper_amount_eur, conds)  # fmt: skip
    order_id = None
    if paper_amount_eur is not None and act is Action.BUY:
        order_id = place_order(repo, wl, instrument, "compra", now, paper_amount_eur,
                               note=f"dal diario: {thesis[:80]}")  # fmt: skip
    elif paper_sell_all and act is Action.SELL:
        order_id = place_order(repo, wl, instrument, "vendi", now, sell_all=True,
                               note="dal diario")  # fmt: skip
    price = (card.get("prezzo_quotazione") or card.get("price")) if card else None
    currency = (card.get("valuta_quotazione") or card.get("currency")) if card else None
    entry_id = repo.save_journal(
        JournalEntryRow(
            created_at=t,
            decided=local_day(t),
            instrument=instrument,
            kind="decisione",
            action=act.value,
            price=Decimal(str(price)) if price is not None else None,
            currency=currency,
            snapshot_id=card.get("snapshot_id") if card else None,
            buy_check_id=buy_check_id,
            paper_order_id=order_id,
            thesis=thesis.strip(),
            exit_condition=exit_condition.strip(),
            note=note.strip(),
            conditions=conds,
            parent_id=parent_id,
        )
    )
    return {"id": entry_id, "ordine_simulato": order_id, "in_attesa": False}


def _hold(
    repo: Repository,
    instrument: str,
    t: datetime,
    card: dict[str, Any] | None,
    reasons: list[str],
    hours: int,
    thesis: str,
    exit_condition: str,
    note: str,
    buy_check_id: int | None,
    paper_amount_eur: float | None,
    conds: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Acquisto fuori piano: si salva l'attesa, non la decisione (ADR 0060)."""
    price = (card.get("prezzo_quotazione") or card.get("price")) if card else None
    wid = repo.save_journal(
        JournalEntryRow(
            created_at=t,
            decided=local_day(t),
            instrument=instrument,
            kind="attesa",
            action=Action.BUY.value,
            price=Decimal(str(price)) if price is not None else None,
            currency=((card.get("valuta_quotazione") or card.get("currency")) if card else None),
            snapshot_id=card.get("snapshot_id") if card else None,
            buy_check_id=buy_check_id,
            thesis=thesis.strip(),
            exit_condition=exit_condition.strip(),
            note=note.strip(),
            conditions=conds,
            wait={"motivi": reasons, "ore": hours, "ordine_simulato_eur": paper_amount_eur},
        )
    )
    return {
        "id": wid,
        "ordine_simulato": None,
        "in_attesa": True,
        "motivi": reasons,
        **cooling.wait_state(t, t, hours),
    }


def _waits(repo: Repository) -> tuple[list[JournalEntryRow], set[int]]:
    rows = repo.journal()
    closed = {r.parent_id for r in rows if r.parent_id and r.kind in ("decisione", "annullata")}
    return [r for r in rows if r.kind == "attesa"], closed


def _open_wait(repo: Repository, wait_id: int) -> JournalEntryRow:
    waits, closed = _waits(repo)
    row = next((r for r in waits if r.id == wait_id), None)
    if row is None:
        raise ValueError(f"attesa {wait_id} non trovata")
    if wait_id in closed:
        raise ValueError(f"attesa {wait_id} gia' confermata o annullata")
    return row


def confirm_wait(
    repo: Repository, wl: Watchlist, wait_id: int, now: Callable[[], datetime]
) -> dict[str, Any]:
    """Finite le ore di attesa, l'acquisto diventa decisione col prezzo e la scheda di ora."""
    row = _open_wait(repo, wait_id)
    w = row.wait or {}
    hours = int(w.get("ore", cooling.COOLING_HOURS))
    state = cooling.wait_state(row.created_at, now(), hours)
    if not state["pronto"]:
        raise ValueError(f"periodo di riflessione non finito: mancano {state['ore_mancanti']} ore")
    out = add_decision(
        repo, wl, row.instrument, Action.BUY.value, now, row.thesis, row.exit_condition,
        row.note, row.buy_check_id, w.get("ordine_simulato_eur"), conditions=row.conditions,
        parent_id=row.id,
    )  # fmt: skip
    return {**out, "attesa": wait_id}


def cancel_wait(repo: Repository, wait_id: int, now: Callable[[], datetime], note: str = "") -> int:
    """L'acquisto in attesa si lascia perdere (resta nel diario come annullato)."""
    row = _open_wait(repo, wait_id)
    t = now()
    return repo.save_journal(
        JournalEntryRow(
            created_at=t,
            decided=local_day(t),
            instrument=row.instrument,
            kind="annullata",
            parent_id=row.id,
            note=note.strip(),
        )
    )


def waits_view(repo: Repository, now: datetime) -> list[dict[str, Any]]:
    """Acquisti in attesa e come sono finiti quelli passati (il piu' recente prima)."""
    rows = repo.journal()
    by_parent = {
        r.parent_id: r for r in rows if r.parent_id and r.kind in ("decisione", "annullata")
    }
    out = []
    for r in reversed([r for r in rows if r.kind == "attesa"]):
        w = r.wait or {}
        end = by_parent.get(r.id)
        item = {
            "id": r.id,
            "titolo": r.instrument,
            "creata": r.created_at.isoformat(),
            "prezzo": float(r.price) if r.price is not None else None,
            "valuta": r.currency,
            "tesi": r.thesis,
            "motivi": w.get("motivi", []),
            "ordine_simulato_eur": w.get("ordine_simulato_eur"),
            "esito": "aperta"
            if end is None
            else ("confermata" if end.kind == "decisione" else "annullata"),  # fmt: skip
            "decisione": end.id if end is not None and end.kind == "decisione" else None,
        }
        item.update(cooling.wait_state(r.created_at, now, int(w.get("ore", cooling.COOLING_HOURS))))
        out.append(item)
    return out


def ready_waits(repo: Repository, now: datetime) -> list[dict[str, Any]]:
    """Attese aperte con il periodo di riflessione finito (per l'avviso Telegram)."""
    return [w for w in waits_view(repo, now) if w["esito"] == "aperta" and w["pronto"]]


def _conditions_json(raw: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """Condizioni validate, nella forma salvata; None se non ce ne sono."""
    conds = thesis_rules.parse(raw)
    return [c.model_dump(mode="json") for c in conds] or None


def _decision(repo: Repository, entry_id: int) -> JournalEntryRow:
    row = next((r for r in repo.journal() if r.id == entry_id), None)
    if row is None or row.kind != "decisione":
        raise ValueError(f"decisione {entry_id} non trovata")
    return row


def add_review(
    repo: Repository, entry_id: int, months: int, note: str, now: Callable[[], datetime]
) -> int:
    if months not in HORIZONS:
        raise ValueError(f"le revisioni sono a {HORIZONS} mesi")
    parent = _decision(repo, entry_id)
    if not note.strip():
        raise ValueError("scrivi una nota di revisione")
    t = now()
    return repo.save_journal(
        JournalEntryRow(
            created_at=t,
            decided=local_day(t),
            instrument=parent.instrument,
            kind="revisione",
            parent_id=entry_id,
            horizon_months=months,
            note=note.strip(),
        )  # fmt: skip
    )


def add_correction(
    repo: Repository,
    entry_id: int,
    now: Callable[[], datetime],
    thesis: str | None = None,
    exit_condition: str | None = None,
    note: str = "",
    conditions: list[dict[str, Any]] | None = None,
) -> int:
    """Correzione datata; ``conditions`` (anche vuota) sostituisce le condizioni della
    tesi, None le lascia come sono."""
    parent = _decision(repo, entry_id)
    if thesis is None and exit_condition is None and conditions is None and not note.strip():
        raise ValueError("niente da correggere")
    conds = _conditions_json(conditions) if conditions is not None else None
    if conditions is not None and conds is None:
        conds = []  # condizioni tolte: lista vuota, diversa da "non cambiate"
    t = now()
    return repo.save_journal(
        JournalEntryRow(
            created_at=t,
            decided=local_day(t),
            instrument=parent.instrument,
            kind="correzione",
            parent_id=entry_id,
            thesis=(thesis if thesis is not None else parent.thesis).strip(),
            exit_condition=(
                exit_condition if exit_condition is not None else parent.exit_condition
            ).strip(),
            note=note.strip(),
            conditions=conds,
        )
    )


def effective_conditions(
    decision: JournalEntryRow, corrections: list[JournalEntryRow]
) -> list[thesis_rules.Condition]:
    """Condizioni in vigore: quelle dell'ultima correzione che le ha toccate, altrimenti
    quelle della decisione."""
    for c in reversed(corrections):
        if c.conditions is not None:
            return thesis_rules.parse(c.conditions)
    return thesis_rules.parse(decision.conditions)


def _thesis_check(
    d: JournalEntryRow, corrections: list[JournalEntryRow], cards: dict[str, dict[str, Any]]
) -> list[thesis_rules.ConditionResult]:
    conds = effective_conditions(d, corrections)
    if not conds:
        return []
    values = thesis_rules.card_values(
        cards.get(d.instrument), float(d.price) if d.price is not None else None
    )
    return thesis_rules.check(conds, values)


def broken_theses(repo: Repository, as_of: datetime) -> list[dict[str, Any]]:
    """Condizioni rotte oggi sull'ultima decisione di ogni titolo (le precedenti sono
    superate dalla piu' recente)."""
    rows = repo.journal()
    latest: dict[str, JournalEntryRow] = {}
    for r in rows:
        if r.kind == "decisione":
            latest[r.instrument] = r
    if not latest:
        return []
    cards = {c["id"]: c for c in latest_cards(repo, as_of)["schede"]}
    out = []
    for d in latest.values():
        corrections = [r for r in rows if r.parent_id == d.id and r.kind == "correzione"]
        for res in _thesis_check(d, corrections, cards):
            if res.status == "rotta":
                out.append({"id": d.id, "titolo": d.instrument, "condizione": res})
    return out


def journal_view(
    repo: Repository, wl: Watchlist, as_of: datetime, settings: Settings
) -> dict[str, Any]:
    """Decisioni con correzioni, revisioni scritte e revisioni calcolate."""
    rows = repo.journal()
    decisions = [r for r in rows if r.kind == "decisione"]
    ids = {r.instrument for r in decisions} | set(settings.paper_benchmark)
    market = Market(repo, wl, ids, as_of) if decisions else None
    cards = {c["id"]: c for c in latest_cards(repo, as_of)["schede"]} if decisions else {}
    today = local_day(as_of)
    out = []
    due: list[dict[str, Any]] = []
    for d in reversed(decisions):
        children = [r for r in rows if r.parent_id == d.id]
        corrections = [r for r in children if r.kind == "correzione"]
        notes = {r.horizon_months: r for r in children if r.kind == "revisione"}
        last = corrections[-1] if corrections else d
        reviews = []
        for m in HORIZONS:
            rv = review(Action(d.action or "aspetto"), d.decided, m, today, None, None)
            end = min(rv.due, today)
            stock = market.ret(d.instrument, d.decided, end) if market else None
            bench = market.bench_ret(settings.paper_benchmark, d.decided, end) if market else None
            rv = review(Action(d.action or "aspetto"), d.decided, m, today, stock, bench)
            item = rv.model_dump(mode="json")
            written = notes.get(m)
            item["nota"] = written.note if written else None
            item["da_rivedere"] = rv.reached and written is None
            if item["da_rivedere"]:
                due.append({"id": d.id, "titolo": d.instrument, "mesi": m})
            reviews.append(item)
        out.append(
            {
                "id": d.id,
                "creata": d.created_at.isoformat(),
                "giorno": d.decided.isoformat(),
                "titolo": d.instrument,
                "azione": d.action,
                "azione_testo": ACTION_LABELS[Action(d.action or "aspetto")],
                "prezzo": float(d.price) if d.price is not None else None,
                "valuta": d.currency,
                "scheda_id": d.snapshot_id,
                "checklist_id": d.buy_check_id,
                "ordine_simulato": d.paper_order_id,
                "tesi": last.thesis,
                "uscita": last.exit_condition,
                "nota": d.note,
                "correzioni": [
                    {
                        "il": c.created_at.isoformat(),
                        "tesi": c.thesis,
                        "uscita": c.exit_condition,
                        "nota": c.note,
                    }
                    for c in corrections
                ],  # fmt: skip
                "revisioni": reviews,
                "condizioni": [
                    r.model_dump(mode="json") for r in _thesis_check(d, corrections, cards)
                ],
            }
        )
    return {
        "as_of": as_of.isoformat(),
        "decisioni": out,
        "in_attesa": waits_view(repo, as_of),
        "da_rivedere": due,
        "benchmark_pesi": settings.paper_benchmark,
        "versione_modello": MODEL_VERSION,
        "metriche_tesi": {
            k: {"etichetta": lbl, "percentuale": pct}
            for k, (lbl, pct) in thesis_rules.METRICS.items()
        },
        "avvertenza": DISCLAIMER,
    }


def _shift(day: date, months: int) -> date:
    """Stesso giorno ``months`` mesi dopo (o prima, se negativo), all'ultimo del mese."""
    m = day.month - 1 + months
    y, m = day.year + m // 12, m % 12 + 1
    last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m, min(day.day, last))


def _excess(
    market: Market, weights: Mapping[str, float], iid: str, start: date, end: date
) -> float | None:
    s, b = market.ret(iid, start, end), market.bench_ret(weights, start, end)
    return s - b if s is not None and b is not None else None


def journal_patterns(
    repo: Repository, wl: Watchlist, as_of: datetime, settings: Settings
) -> dict[str, Any]:
    """Errori ricorrenti dalle decisioni del diario (ADR 0054)."""
    decisions = [r for r in repo.journal() if r.kind == "decisione"]
    today = local_day(as_of)
    facts: list[behaviour.DecisionFacts] = []
    if decisions:
        w = settings.paper_benchmark
        market = Market(repo, wl, {r.instrument for r in decisions} | set(w), as_of)
        last_buy: dict[str, date] = {}
        for d in decisions:
            after_end = _shift(d.decided, behaviour.AFTER_MONTHS)
            gain = None
            if d.action == "compro":
                last_buy[d.instrument] = d.decided
            elif d.action == "vendo" and d.instrument in last_buy:
                gain = market.ret(d.instrument, last_buy.pop(d.instrument), d.decided)
            facts.append(
                behaviour.DecisionFacts(
                    id=d.id,
                    instrument=d.instrument,
                    day=d.decided,
                    action=d.action or "aspetto",
                    prior_excess=_excess(
                        market,
                        w,
                        d.instrument,
                        _shift(d.decided, -behaviour.CHASE_MONTHS),
                        d.decided,
                    ),  # fmt: skip
                    after_excess=(
                        _excess(market, w, d.instrument, d.decided, after_end)
                        if after_end <= today
                        else None
                    ),
                    since_return=market.ret(d.instrument, d.decided, today),
                    sale_gain=gain,
                )
            )
    patterns = behaviour.find_patterns(facts, today)
    return {
        "as_of": as_of.isoformat(),
        "decisioni": len(facts),
        "abitudini": [p.model_dump(mode="json") for p in patterns],
        "trovate": [p.key for p in patterns if p.found],
        "versione_modello": behaviour.MODEL_VERSION,
        "nota": (
            "Le abitudini si cercano sui rendimenti in euro del titolo e del benchmark "
            "prima e dopo ogni decisione. Con poche decisioni i numeri dicono poco: "
            "un caso isolato puo' essere sfortuna."
        ),
        "avvertenza": DISCLAIMER,
    }
