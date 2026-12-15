"""Fiscalita' italiana dell'investitore privato (ADR 0039). Motore puro.

Regole in vigore nel 2026 (TUIR artt. 44, 67, 68; D.Lgs. 461/1997; D.M. 13/12/2011),
scritte qui una volta e da ricontrollare quando cambia la legge (``RULES_VERSION``):

- **Aliquote**: 26% sui redditi finanziari; 12,5% su titoli di Stato italiani ed esteri
  della "white list" e sovranazionali. Per compensare, i risultati dei titoli di Stato
  contano per il 48,08% (12,5 / 26), cosi' l'aliquota resta quella giusta.
- **Due famiglie di redditi**:
  - *redditi diversi* (art. 67): plusvalenze e minusvalenze di azioni, obbligazioni, ETC,
    ETN, certificati; si compensano tra loro;
  - *redditi di capitale* (art. 44): i guadagni degli ETF e dei fondi (e i dividendi).
    Sono tassati per intero e **non** si compensano con le perdite. Le *perdite* su ETF
    e fondi pero' sono redditi diversi: entrano nello zainetto e compensano plusvalenze
    di azioni, obbligazioni o ETC.
- **Zainetto fiscale**: una minusvalenza si puo' usare fino al 31 dicembre del quarto
  anno dopo quello in cui e' realizzata; si usano prima le piu' vecchie.
- **Regime amministrato**: la banca tassa ogni vendita in guadagno subito, usando lo
  zainetto disponibile in quel momento; una perdita successiva non restituisce l'imposta
  gia' pagata, va nello zainetto. **Regime dichiarativo**: si somma tutto l'anno nel
  quadro RT; una perdita di dicembre compensa anche un guadagno di gennaio.
- **Costo fiscale**: costo medio ponderato, commissioni comprese, in euro al cambio del
  giorno di ogni operazione (art. 68, comma 6 e art. 9 TUIR).
- **Imposta di bollo** 0,2% all'anno sul valore dei titoli (per le persone fisiche senza
  tetto); con un broker estero in regime dichiarativo al suo posto c'e' l'**IVAFE**, sempre
  0,2%, da versare con la dichiarazione.
- **ETF non armonizzati** (non UCITS, per esempio domiciliati negli USA): tassazione
  diversa e sfavorevole, che la piattaforma non calcola: li segnala soltanto.

La piattaforma non e' un CAF: i numeri sono una stima per decidere, da confrontare con
il rendiconto del broker.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

RULES_VERSION = "IT-2026.1"
RATE = 0.26
RATE_GOVT = 0.125
GOVT_WEIGHT = 0.4808  # 12,5 / 26 arrotondato come nel D.M. 13/12/2011
STAMP_DUTY = 0.002  # imposta di bollo, annua
IVAFE = 0.002
CARRY_YEARS = 4
_EPS = 1e-9


class Category(StrEnum):
    STOCK = "azione"
    ETF = "etf_armonizzato"  # ETF UCITS e fondi armonizzati
    ETF_NON_UCITS = "etf_non_armonizzato"
    ETC = "etc_etn"  # ETC, ETN, certificati
    BOND = "obbligazione"
    GOVT = "titolo_di_stato"  # titoli di Stato italiani e white list, sovranazionali


CATEGORY_LABELS = {
    Category.STOCK: "Azione",
    Category.ETF: "ETF o fondo armonizzato (UCITS)",
    Category.ETF_NON_UCITS: "ETF non armonizzato (non UCITS)",
    Category.ETC: "ETC, ETN o certificato",
    Category.BOND: "Obbligazione societaria",
    Category.GOVT: "Titolo di Stato (white list)",
}


class Regime(StrEnum):
    ADMINISTERED = "amministrato"
    DECLARATIVE = "dichiarativo"


class Side(StrEnum):
    BUY = "acquisto"
    SELL = "vendita"


class Operation(BaseModel):
    """Un'operazione del conto, gia' in euro (controvalore al cambio del giorno)."""

    model_config = ConfigDict(frozen=True)

    day: date
    instrument: str
    category: Category
    side: Side
    quantity: float = Field(gt=0)
    amount_eur: float = Field(ge=0)  # controvalore lordo
    fees_eur: float = Field(default=0.0, ge=0)


class Realized(BaseModel):
    """Risultato di una vendita (o rimborso), prima delle imposte."""

    model_config = ConfigDict(frozen=True)

    day: date
    instrument: str
    category: Category
    result_eur: float  # positivo = guadagno, negativo = perdita
    proceeds_eur: float | None = None
    cost_eur: float | None = None


class LossCarry(BaseModel):
    """Una minusvalenza nello zainetto (gia' pesata: 48,08% per i titoli di Stato)."""

    model_config = ConfigDict(frozen=True)

    year: int  # anno di realizzo
    amount_eur: float  # importo ancora disponibile, positivo
    origin: str = ""

    @property
    def expires(self) -> date:
        return date(self.year + CARRY_YEARS, 12, 31)


class TaxLine(BaseModel):
    model_config = ConfigDict(frozen=True)

    day: date
    instrument: str
    category: Category
    result_eur: float
    kind: str  # reddito_di_capitale / reddito_diverso / perdita / non_calcolato
    taxable_eur: float  # base imponibile dopo lo zainetto (pesata per i titoli di Stato)
    offset_eur: float  # zainetto usato
    tax_eur: float
    note: str = ""


class TaxResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    rules: str = RULES_VERSION
    regime: Regime
    lines: list[TaxLine]
    by_year: dict[int, dict[str, float]]
    tax_total_eur: float
    carry: list[LossCarry]  # zainetto rimasto, con scadenza
    expired: list[LossCarry]  # minusvalenze scadute senza essere usate
    warnings: list[str]


# --- costo medio ponderato ----------------------------------------------------------------


def realize(ops: Sequence[Operation]) -> tuple[list[Realized], dict[str, dict[str, float]]]:
    """Operazioni -> risultati delle vendite al costo medio ponderato, piu' le posizioni
    rimaste ``{titolo: {quantita, costo_eur}}``. Una vendita oltre il posseduto e' un errore
    dei dati e viene segnalata con un'eccezione."""
    qty: dict[str, float] = defaultdict(float)
    cost: dict[str, float] = defaultdict(float)
    out: list[Realized] = []
    for o in sorted(ops, key=lambda x: (x.day, 0 if x.side is Side.BUY else 1)):
        if o.side is Side.BUY:
            qty[o.instrument] += o.quantity
            cost[o.instrument] += o.amount_eur + o.fees_eur
            continue
        held = qty[o.instrument]
        if o.quantity > held + _EPS:
            raise ValueError(
                f"{o.day.isoformat()} vendita di {o.quantity:g} {o.instrument}: "
                f"in portafoglio solo {held:g}"
            )
        share = o.quantity / held
        c = cost[o.instrument] * share
        proceeds = o.amount_eur - o.fees_eur
        out.append(
            Realized(
                day=o.day,
                instrument=o.instrument,
                category=o.category,
                result_eur=proceeds - c,
                proceeds_eur=proceeds,
                cost_eur=c,
            )
        )
        qty[o.instrument] = held - o.quantity
        cost[o.instrument] -= c
        if qty[o.instrument] <= _EPS:
            qty.pop(o.instrument)
            cost.pop(o.instrument)
    positions = {k: {"quantita": qty[k], "costo_eur": cost[k]} for k in qty}
    return out, positions


# --- zainetto ------------------------------------------------------------------------------


@dataclass
class _Loss:
    year: int
    amount: float
    origin: str


class _Bag:
    def __init__(self, initial: Iterable[LossCarry]) -> None:
        self.items = [
            _Loss(c.year, c.amount_eur, c.origin) for c in sorted(initial, key=lambda c: c.year)
        ]
        self.expired: list[LossCarry] = []

    def expire(self, day: date) -> None:
        keep = []
        for it in self.items:
            if date(it.year + CARRY_YEARS, 12, 31) < day:
                if it.amount > _EPS:
                    self.expired.append(
                        LossCarry(year=it.year, amount_eur=it.amount, origin=it.origin)
                    )
            else:
                keep.append(it)
        self.items = keep

    def add(self, year: int, amount: float, origin: str) -> None:
        self.items.append(_Loss(year, float(amount), origin))
        self.items.sort(key=lambda x: x.year)

    def use(self, amount: float, year: int) -> float:
        """Usa fino a ``amount`` di minusvalenze realizzate entro ``year`` (le piu' vecchie
        prima)."""
        used = 0.0
        for it in self.items:
            if it.year > year or used >= amount - _EPS:
                continue
            take = min(it.amount, amount - used)
            it.amount -= take
            used += take
        self.items = [i for i in self.items if i.amount > _EPS]
        return used

    def state(self) -> list[LossCarry]:
        return [LossCarry(year=i.year, amount_eur=i.amount, origin=i.origin) for i in self.items]


def _weight(cat: Category) -> float:
    return GOVT_WEIGHT if cat is Category.GOVT else 1.0


def compute_tax(
    realized: Sequence[Realized],
    regime: Regime = Regime.ADMINISTERED,
    carry: Sequence[LossCarry] = (),
    as_of: date | None = None,
) -> TaxResult:
    """Imposte sui risultati realizzati, con lo zainetto iniziale ``carry``."""
    bag = _Bag(carry)
    lines: list[TaxLine] = []
    warnings: list[str] = []
    events = sorted(realized, key=lambda r: r.day)
    if regime is Regime.ADMINISTERED:
        for r in events:
            bag.expire(r.day)
            lines.append(_administered(r, bag))
    else:
        by_year: dict[int, list[Realized]] = defaultdict(list)
        for r in events:
            by_year[r.day.year].append(r)
        for year in sorted(by_year):
            bag.expire(date(year, 1, 1))
            lines += _declarative_year(year, by_year[year], bag)
    if as_of is not None:
        bag.expire(as_of)
    if any(r.category is Category.ETF_NON_UCITS for r in events):
        warnings.append(
            "ETF non armonizzati (non UCITS): la tassazione e' diversa e sfavorevole e non e' "
            "calcolata; per un investitore italiano conviene l'equivalente UCITS"
        )
    years: dict[int, dict[str, float]] = {}
    for ln in lines:
        y = years.setdefault(
            ln.day.year, {"imposta": 0.0, "guadagni": 0.0, "perdite": 0.0, "zainetto_usato": 0.0}
        )
        y["imposta"] += ln.tax_eur
        y["zainetto_usato"] += ln.offset_eur
        if ln.result_eur >= 0:
            y["guadagni"] += ln.result_eur
        else:
            y["perdite"] += -ln.result_eur
    return TaxResult(
        regime=regime,
        lines=lines,
        by_year=years,
        tax_total_eur=sum(ln.tax_eur for ln in lines),
        carry=bag.state(),
        expired=bag.expired,
        warnings=warnings,
    )


def _not_computed(r: Realized) -> TaxLine:
    return TaxLine(
        day=r.day,
        instrument=r.instrument,
        category=r.category,
        result_eur=r.result_eur,
        kind="non_calcolato",
        taxable_eur=0.0,
        offset_eur=0.0,
        tax_eur=0.0,
        note="ETF non armonizzato: imposta non calcolata",
    )


def _loss(r: Realized, bag: _Bag) -> TaxLine:
    amount = -r.result_eur * _weight(r.category)
    bag.add(r.day.year, amount, f"{r.instrument} {r.day.isoformat()}")
    return TaxLine(
        day=r.day,
        instrument=r.instrument,
        category=r.category,
        result_eur=r.result_eur,
        kind="perdita",
        taxable_eur=0.0,
        offset_eur=0.0,
        tax_eur=0.0,
        note=f"nello zainetto fino al 31/12/{r.day.year + CARRY_YEARS}",
    )


def _capital_income(r: Realized) -> TaxLine:
    return TaxLine(
        day=r.day,
        instrument=r.instrument,
        category=r.category,
        result_eur=r.result_eur,
        kind="reddito_di_capitale",
        taxable_eur=r.result_eur,
        offset_eur=0.0,
        tax_eur=r.result_eur * RATE,
        note="guadagno su ETF: reddito di capitale, lo zainetto non si usa",
    )


def _administered(r: Realized, bag: _Bag) -> TaxLine:
    if r.category is Category.ETF_NON_UCITS:
        return _not_computed(r)
    if r.result_eur < 0:
        return _loss(r, bag)
    if r.category is Category.ETF:
        return _capital_income(r)
    weighted = r.result_eur * _weight(r.category)
    used = bag.use(weighted, r.day.year)
    taxable = weighted - used
    return TaxLine(
        day=r.day,
        instrument=r.instrument,
        category=r.category,
        result_eur=r.result_eur,
        kind="reddito_diverso",
        taxable_eur=taxable,
        offset_eur=used,
        tax_eur=taxable * RATE,
        note="pesato al 48,08% (titolo di Stato)" if r.category is Category.GOVT else "",
    )


def _declarative_year(year: int, events: list[Realized], bag: _Bag) -> list[TaxLine]:
    """Quadro RT: nell'anno le perdite compensano i guadagni (redditi diversi), il saldo
    negativo va nello zainetto, quello positivo usa lo zainetto degli anni prima."""
    lines: list[TaxLine] = []
    gains: list[tuple[Realized, float]] = []
    losses = 0.0
    for r in events:
        if r.category is Category.ETF_NON_UCITS:
            lines.append(_not_computed(r))
        elif r.result_eur >= 0 and r.category is Category.ETF:
            lines.append(_capital_income(r))
        elif r.result_eur >= 0:
            gains.append((r, r.result_eur * _weight(r.category)))
        else:
            losses += -r.result_eur * _weight(r.category)
            lines.append(
                TaxLine(
                    day=r.day,
                    instrument=r.instrument,
                    category=r.category,
                    result_eur=r.result_eur,
                    kind="perdita",
                    taxable_eur=0.0,
                    offset_eur=0.0,
                    tax_eur=0.0,
                    note="compensata nell'anno; il resto nello zainetto",
                )
            )
    total_gain = sum(w for _, w in gains)
    in_year = min(losses, total_gain)
    rest_loss = losses - in_year
    if rest_loss > _EPS:
        bag.add(year, rest_loss, f"saldo negativo {year}")
    net = total_gain - in_year
    used = bag.use(net, year - 1) if net > _EPS else 0.0
    # Ripartizione proporzionale sulle singole vendite, solo per mostrarle riga per riga.
    for r, w in gains:
        share = w / total_gain if total_gain > _EPS else 0.0
        offset = (in_year + used) * share
        taxable = max(0.0, w - offset)
        lines.append(
            TaxLine(
                day=r.day,
                instrument=r.instrument,
                category=r.category,
                result_eur=r.result_eur,
                kind="reddito_diverso",
                taxable_eur=taxable,
                offset_eur=offset,
                tax_eur=taxable * RATE,
                note="pesato al 48,08% (titolo di Stato)" if r.category is Category.GOVT else "",
            )
        )
    return sorted(lines, key=lambda ln: ln.day)


def sale_tax_preview(
    gain_eur: float,
    category: Category,
    carry: Sequence[LossCarry],
    day: date,
) -> dict[str, float | str]:
    """Imposta se si vendesse oggi una posizione con questo risultato (regime amministrato,
    zainetto attuale): quanto zainetto si userebbe e quanto resterebbe in tasca."""
    res = compute_tax(
        [Realized(day=day, instrument="?", category=category, result_eur=gain_eur)],
        Regime.ADMINISTERED,
        carry,
    )
    ln = res.lines[0]
    return {
        "imposta_eur": ln.tax_eur,
        "zainetto_usato_eur": ln.offset_eur,
        "netto_eur": gain_eur - ln.tax_eur,
        "tipo": ln.kind,
    }


def stamp_duty(value_eur: float, days: int, rate: float = STAMP_DUTY) -> float:
    """Imposta di bollo (o IVAFE) pro rata sui giorni di possesso."""
    return value_eur * rate * days / 365.0


def expiring(carry: Sequence[LossCarry], today: date, within_days: int = 365) -> list[LossCarry]:
    """Minusvalenze che scadono entro ``within_days``: da usare realizzando un guadagno."""
    return [c for c in carry if 0 <= (c.expires - today).days <= within_days]


HARVESTABLE = frozenset({Category.STOCK, Category.ETC, Category.BOND, Category.GOVT})


class HarvestIdea(BaseModel):
    """Vendere (e se si vuole ricomprare) una parte di una posizione in guadagno per usare
    una minusvalenza prima che scada (ADR 0047)."""

    model_config = ConfigDict(frozen=True)

    instrument: str
    category: Category
    gain_to_realize_eur: float  # guadagno da realizzare
    share_to_sell: float  # quota della posizione da vendere (0-1)
    loss_used_eur: float  # minusvalenza usata (pesata per i titoli di Stato)
    tax_saved_eur: float


def harvest_ideas(
    loss_eur: float,
    positions: Sequence[tuple[str, Category, float]],  # (titolo, categoria, guadagno latente)
) -> list[HarvestIdea]:
    """Quali guadagni latenti realizzare per usare ``loss_eur`` di zainetto: solo redditi
    diversi (azioni, ETC, obbligazioni, titoli di Stato); i guadagni degli ETF sono redditi
    di capitale e non si compensano. Prima i guadagni piu' grandi, cosi' si vendono meno
    posizioni. In Italia non c'e' una regola che vieti di ricomprare subito."""
    left = loss_eur
    out: list[HarvestIdea] = []
    for inst, cat, gain in sorted(positions, key=lambda p: -p[2]):
        if left <= 0.01:
            break
        if cat not in HARVESTABLE or gain <= 0:
            continue
        weight = _weight(cat)
        usable = gain * weight  # una plusvalenza di titoli di Stato vale il 48,08%
        used = min(left, usable)
        realize = used / weight
        left -= used
        out.append(
            HarvestIdea(
                instrument=inst,
                category=cat,
                gain_to_realize_eur=realize,
                share_to_sell=min(1.0, realize / gain),
                loss_used_eur=used,
                tax_saved_eur=used * RATE,
            )
        )
    return out
