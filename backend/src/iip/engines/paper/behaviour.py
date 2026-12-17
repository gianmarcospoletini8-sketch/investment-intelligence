"""Errori ricorrenti dal diario (ADR 0054). Motore puro.

Dalle decisioni scritte nel diario, con i rendimenti in euro del titolo e del benchmark
calcolati prima e dopo ogni decisione, cerca quattro abitudini note agli studi di finanza
comportamentale:

- **rincorsa**: comprare dopo un forte rialzo (titolo sopra il benchmark di almeno 10
  punti nei 3 mesi prima);
- **vendere presto i vincitori**: vendere in guadagno un titolo che nei 6 mesi dopo batte
  il benchmark di almeno 5 punti;
- **tenere i perdenti**: titoli comprati, mai venduti, in perdita di almeno il 20% da oltre
  6 mesi;
- **operare troppo**: almeno 12 decisioni "compro" o "vendo" negli ultimi 90 giorni,
  oppure almeno 3 giri compro-vendo con durata mediana sotto i 3 mesi.

Un'abitudine si segnala solo quando si ripete (almeno 2 casi e, dove ha senso, almeno il
40% delle decisioni dello stesso tipo): un caso isolato puo' essere sfortuna.
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import median

from pydantic import BaseModel, ConfigDict

MODEL_VERSION = "1.0"
CHASE_EXCESS = 0.10  # rialzo sopra il benchmark nei 3 mesi prima dell'acquisto
CHASE_MONTHS = 3
EARLY_SELL_EXCESS = 0.05  # il titolo venduto batte il benchmark dopo
AFTER_MONTHS = 6
LOSER_DROP = -0.20
LOSER_DAYS = 183
BUSY_DECISIONS = 12
BUSY_DAYS = 90
SHORT_HOLD_DAYS = 91
MIN_CASES = 2
MIN_SHARE = 0.40
MIN_ROUND_TRIPS = 3


class DecisionFacts(BaseModel):
    """Una decisione con i numeri calcolati dai prezzi (None se mancano)."""

    model_config = ConfigDict(frozen=True)

    id: int
    instrument: str
    day: date
    action: str  # compro / non_compro / vendo / aspetto
    prior_excess: float | None = None  # titolo meno benchmark, 3 mesi prima
    after_excess: float | None = None  # titolo meno benchmark, 6 mesi dopo (se trascorsi)
    since_return: float | None = None  # titolo dal giorno della decisione a oggi
    sale_gain: float | None = None  # per "vendo": titolo dall'ultimo "compro" alla vendita


class Pattern(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    label: str
    found: bool
    cases: int
    out_of: int
    examples: list[int]  # numeri delle decisioni
    text: str
    hint: str


def _share(n: int, d: int) -> float:
    return n / d if d else 0.0


def chase(facts: list[DecisionFacts]) -> Pattern:
    buys = [f for f in facts if f.action == "compro" and f.prior_excess is not None]
    hit = [f for f in buys if f.prior_excess is not None and f.prior_excess >= CHASE_EXCESS]
    found = len(hit) >= MIN_CASES and _share(len(hit), len(buys)) >= MIN_SHARE
    after = [f.after_excess for f in hit if f.after_excess is not None]
    tail = (
        f" Nei 6 mesi dopo, in media, questi titoli hanno fatto {sum(after) / len(after):+.1%}"
        " rispetto al benchmark."
        if after
        else ""
    )
    return Pattern(
        key="rincorsa",
        label="Compri dopo forti rialzi",
        found=found,
        cases=len(hit),
        out_of=len(buys),
        examples=[f.id for f in hit][-5:],
        text=(
            f"{len(hit)} acquisti su {len(buys)} sono arrivati dopo 3 mesi di almeno "
            f"{CHASE_EXCESS:.0%} sopra il benchmark.{tail}"
        ),
        hint="Prima di comprare dopo un rialzo, controlla se il prezzo e' ancora sotto il "
        "tuo prezzo di ingresso: un titolo salito molto ha meno margine.",
    )


def early_sells(facts: list[DecisionFacts]) -> Pattern:
    sells = [f for f in facts if f.action == "vendo" and f.sale_gain is not None]
    winners = [f for f in sells if f.sale_gain is not None and f.sale_gain > 0]
    judged = [f for f in winners if f.after_excess is not None]
    hit = [f for f in judged if f.after_excess is not None and f.after_excess >= EARLY_SELL_EXCESS]
    found = len(hit) >= MIN_CASES and _share(len(hit), len(judged)) >= MIN_SHARE
    return Pattern(
        key="vendi_presto",
        label="Vendi presto i titoli in guadagno",
        found=found,
        cases=len(hit),
        out_of=len(judged),
        examples=[f.id for f in hit][-5:],
        text=(
            f"{len(hit)} vendite in guadagno su {len(judged)} (con 6 mesi gia' trascorsi) "
            f"sono state seguite da almeno {EARLY_SELL_EXCESS:.0%} sopra il benchmark."
        ),
        hint="Prima di vendere un titolo in guadagno, rileggi la tesi: se regge ancora, "
        "il guadagno da solo non e' un motivo per vendere.",
    )


def held_losers(facts: list[DecisionFacts], today: date) -> Pattern:
    last_buy: dict[str, DecisionFacts] = {}
    for f in sorted(facts, key=lambda x: (x.day, x.id)):
        if f.action == "compro":
            last_buy[f.instrument] = f
        elif f.action == "vendo":
            last_buy.pop(f.instrument, None)
    open_buys = list(last_buy.values())
    hit = [
        f
        for f in open_buys
        if f.since_return is not None
        and f.since_return <= LOSER_DROP
        and (today - f.day).days >= LOSER_DAYS
    ]
    found = len(hit) >= MIN_CASES
    return Pattern(
        key="tieni_perdenti",
        label="Tieni troppo i titoli in perdita",
        found=found,
        cases=len(hit),
        out_of=len(open_buys),
        examples=[f.id for f in hit][-5:],
        text=(
            f"{len(hit)} titoli comprati e mai venduti su {len(open_buys)} sono in perdita "
            f"di almeno il {-LOSER_DROP:.0%} da oltre 6 mesi."
        ),
        hint="Chiediti se li compreresti oggi a questo prezzo; se no, la perdita gia' "
        "subita non e' un motivo per tenerli (e una minusvalenza si puo' usare).",
    )


def overtrading(facts: list[DecisionFacts], today: date) -> Pattern:
    trades = [f for f in facts if f.action in ("compro", "vendo")]
    recent = [f for f in trades if f.day > today - timedelta(days=BUSY_DAYS)]
    holds: list[int] = []
    bought: dict[str, date] = {}
    trips: list[int] = []
    for f in sorted(trades, key=lambda x: (x.day, x.id)):
        if f.action == "compro":
            bought.setdefault(f.instrument, f.day)
        elif f.instrument in bought:
            holds.append((f.day - bought.pop(f.instrument)).days)
            trips.append(f.id)
    med = median(holds) if holds else None
    busy = len(recent) >= BUSY_DECISIONS
    short = len(holds) >= MIN_ROUND_TRIPS and med is not None and med < SHORT_HOLD_DAYS
    parts = [f"{len(recent)} decisioni compro o vendo negli ultimi {BUSY_DAYS} giorni"]
    if med is not None:
        parts.append(f"{len(holds)} giri compro-vendo con durata mediana di {med:.0f} giorni")
    return Pattern(
        key="troppe_operazioni",
        label="Operi troppo",
        found=busy or short,
        cases=len(recent) if busy or not short else len(holds),
        out_of=len(trades),
        examples=([f.id for f in recent] if busy else trips)[-5:],
        text="; ".join(parts) + ".",
        hint="Ogni operazione costa commissioni, spread e imposte: con un orizzonte di anni "
        "conviene muoversi poco e solo quando la tesi cambia.",
    )


def find_patterns(facts: list[DecisionFacts], today: date) -> list[Pattern]:
    return [chase(facts), early_sells(facts), held_losers(facts, today), overtrading(facts, today)]
