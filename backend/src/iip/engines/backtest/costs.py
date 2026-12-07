"""Costi di transazione e imposte del backtest (docs/METHODOLOGY-quant.md, sezione 8).

Tutti i valori sono parametri salvati con ogni esecuzione in ``calc_run``.

- Commissione: percentuale del controvalore con un minimo in euro.
- Mezzo spread: si paga meta' della differenza denaro-lettera a ogni ordine; dipende dalla
  liquidita' del titolo (controvalore medio scambiato in 20 sedute, in euro).
- Impatto di mercato: un ordine non supera una quota del controvalore medio giornaliero;
  la parte eccedente non viene eseguita (e' dichiarata).
- Imposte sulle transazioni finanziarie (solo acquisti, emittente italiano, francese o
  spagnolo, dedotto dal prefisso ISIN): aliquote datate, la tabella vale per la data
  dell'ordine. Le soglie di capitalizzazione (Italia 500 mln, Francia e Spagna 1 mld) non
  sono verificabili con dati gratuiti: l'imposta si applica sempre (ipotesi prudente).
- Imposta sulle plusvalenze (facoltativa): 26% sulle plusvalenze realizzate e sui
  dividendi, compensazione delle minusvalenze entro il quarto anno successivo (regime
  amministrato italiano). I dividendi non compensano minusvalenze.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

# (paese ISIN, in vigore dal, aliquota sugli acquisti in mercati regolamentati, riferimento)
# Verificate il 2026-12-07: Italia L. 228/2012 art. 1 c. 491 e legge di bilancio 2026
# (0,2% dal 2026-01-01); Francia CGI art. 235 ter ZD (0,3% dal 2017, 0,4% dal 2025-04-01,
# legge di finanze 2025); Spagna Ley 5/2020 (0,2% dal 2021-01-16).
FTT_SCHEDULE: tuple[tuple[str, date, float, str], ...] = (
    ("IT", date(2013, 3, 1), 0.0012, "L. 228/2012, 0,12% nel 2013"),
    ("IT", date(2014, 1, 1), 0.0010, "L. 228/2012"),
    ("IT", date(2026, 1, 1), 0.0020, "legge di bilancio 2026"),
    ("FR", date(2012, 8, 1), 0.0020, "CGI art. 235 ter ZD"),
    ("FR", date(2017, 1, 1), 0.0030, "legge di finanze 2017"),
    ("FR", date(2025, 4, 1), 0.0040, "legge di finanze 2025"),
    ("ES", date(2021, 1, 16), 0.0020, "Ley 5/2020"),
)


def ftt_rate(isin_country: str | None, day: date) -> tuple[float, str | None]:
    """Aliquota dell'imposta sulle transazioni in vigore il giorno ``day`` (0 se nessuna)."""
    rate, ref = 0.0, None
    for country, since, r, source in FTT_SCHEDULE:
        if country == isin_country and since <= day:
            rate, ref = r, source
    return rate, ref


class SpreadTier(BaseModel):
    model_config = ConfigDict(frozen=True)

    min_adv_eur: float  # controvalore medio giornaliero minimo per la fascia
    half_spread_bp: float


class CostModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    commission_rate: float = Field(0.001, ge=0, le=0.05)
    commission_min_eur: float = Field(2.5, ge=0)
    # Fasce di liquidita', dalla piu' liquida; l'ultima vale per tutto il resto. Soglie
    # scelte come ipotesi (grandi, medie e piccole capitalizzazioni europee).
    spread_tiers: tuple[SpreadTier, ...] = (
        SpreadTier(min_adv_eur=25_000_000, half_spread_bp=5),
        SpreadTier(min_adv_eur=2_000_000, half_spread_bp=15),
        SpreadTier(min_adv_eur=0, half_spread_bp=40),
    )
    max_adv_share: float = Field(0.05, gt=0, le=1)
    adv_days: int = Field(20, ge=5)
    ftt: bool = True
    capital_gains_tax: float | None = Field(None, ge=0, le=1)  # es. 0.26
    loss_carry_years: int = 4

    def half_spread(self, adv_eur: float | None) -> float:
        """Mezzo spread come frazione; senza volume noto si usa la fascia meno liquida."""
        if adv_eur is None:
            return self.spread_tiers[-1].half_spread_bp / 10_000
        for tier in self.spread_tiers:
            if adv_eur >= tier.min_adv_eur:
                return tier.half_spread_bp / 10_000
        return self.spread_tiers[-1].half_spread_bp / 10_000

    def commission(self, amount_eur: float) -> float:
        if amount_eur <= 0:
            return 0.0
        return max(self.commission_rate * amount_eur, self.commission_min_eur)


class TradeCost(BaseModel):
    model_config = ConfigDict(frozen=True)

    commission: float = 0.0
    spread: float = 0.0
    ftt: float = 0.0

    @property
    def total(self) -> float:
        return self.commission + self.spread + self.ftt


def trade_cost(
    model: CostModel,
    amount_eur: float,
    buy: bool,
    adv_eur: float | None,
    isin_country: str | None,
    day: date,
) -> TradeCost:
    """Costi di un ordine di ``amount_eur`` (valore assoluto) eseguito il giorno ``day``."""
    if amount_eur <= 0:
        return TradeCost()
    ftt = 0.0
    if buy and model.ftt:
        ftt = ftt_rate(isin_country, day)[0] * amount_eur
    return TradeCost(
        commission=model.commission(amount_eur),
        spread=model.half_spread(adv_eur) * amount_eur,
        ftt=ftt,
    )


class TaxLedger:
    """Imposta sulle plusvalenze in regime amministrato: prelievo a ogni vendita, con le
    minusvalenze compensabili fino al quarto anno solare successivo."""

    def __init__(self, rate: float, carry_years: int = 4):
        self.rate = rate
        self.carry_years = carry_years
        self.losses: list[tuple[int, float]] = []  # (anno di realizzo, importo residuo)
        self.paid = 0.0

    def _expire(self, year: int) -> None:
        self.losses = [(y, v) for y, v in self.losses if year - y <= self.carry_years and v > 0]

    def realize(self, gain: float, day: date) -> float:
        """Registra una plusvalenza (o minusvalenza se negativa); restituisce l'imposta."""
        self._expire(day.year)
        if gain < 0:
            self.losses.append((day.year, -gain))
            return 0.0
        taxable = gain
        kept: list[tuple[int, float]] = []
        for y, v in sorted(self.losses):
            used = min(v, taxable)
            taxable -= used
            if v - used > 0:
                kept.append((y, v - used))
        self.losses = kept
        tax = taxable * self.rate
        self.paid += tax
        return tax

    def dividend(self, amount: float) -> float:
        if amount <= 0:
            return 0.0
        tax = amount * self.rate
        self.paid += tax
        return tax
