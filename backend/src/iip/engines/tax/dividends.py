"""Dividendo netto reale per un investitore residente in Italia (ADR 0046). Motore puro.

Regole (fiscoinvestimenti.it, "Dividendi esteri 2026", verificato il 2026-12-14):

- lo Stato della societa' trattiene una ritenuta alla fonte; con la Convenzione contro le
  doppie imposizioni il massimo per un azionista privato residente in Italia e' di norma il
  15%. Se la banca non applica l'aliquota ridotta, l'eccedenza si chiede a rimborso al fisco
  estero (pratica lunga, spesso a pagamento);
- in Italia il 26% si applica sul dividendo **gia' al netto** della ritenuta estera, senza
  credito d'imposta (regime amministrato e dichiarativo);
- azioni italiane: solo il 26%.

Aliquote interne: USA, Germania, Svizzera da fiscoinvestimenti.it; Francia, Spagna, Paesi
Bassi da GlobeTax (database delle ritenute 2026). USA: 15% con il modulo W-8BEN (valido
tre anni), 30% senza. Francia: 25% di norma, 12,8% per le persone fisiche con il modulo
5000 (sotto il 15% della Convenzione). Regno Unito: nessuna ritenuta.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

ITALIAN_RATE = 0.26
RULES_VERSION = "DIV-2026.1"


class Withholding(BaseModel):
    model_config = ConfigDict(frozen=True)

    country: str
    name: str
    statutory: float  # ritenuta applicata se non si chiede l'aliquota ridotta
    reduced: float  # minimo ottenibile (Convenzione o aliquota interna per persone fisiche)
    how: str  # come ottenere l'aliquota ridotta o il rimborso


WITHHOLDING: dict[str, Withholding] = {
    w.country: w
    for w in (
        Withholding(
            country="US",
            name="Stati Uniti",
            statutory=0.30,
            reduced=0.15,
            how="modulo W-8BEN alla banca (valido 3 anni): la riduzione e' immediata",
        ),
        Withholding(
            country="DE",
            name="Germania",
            statutory=0.26375,
            reduced=0.15,
            how="rimborso dell'11,375% al BZSt (Bundeszentralamt fuer Steuern)",
        ),
        Withholding(
            country="CH",
            name="Svizzera",
            statutory=0.35,
            reduced=0.15,
            how="rimborso del 20% all'AFC (modulo 25) entro 3 anni",
        ),
        Withholding(
            country="FR",
            name="Francia",
            statutory=0.25,
            reduced=0.128,
            how="modulo 5000 alla banca prima dello stacco, o rimborso (modulo 5001)",
        ),
        Withholding(
            country="ES",
            name="Spagna",
            statutory=0.19,
            reduced=0.15,
            how="rimborso del 4% all'Agencia Tributaria",
        ),
        Withholding(
            country="NL",
            name="Paesi Bassi",
            statutory=0.15,
            reduced=0.15,
            how="nessun rimborso: la ritenuta e' gia' al livello della Convenzione",
        ),
        Withholding(
            country="GB", name="Regno Unito", statutory=0.0, reduced=0.0, how="nessuna ritenuta"
        ),
        Withholding(
            country="IT", name="Italia", statutory=0.0, reduced=0.0, how="solo il 26% italiano"
        ),
    )
}


class NetDividend(BaseModel):
    model_config = ConfigDict(frozen=True)

    country: str | None
    gross: float
    foreign_withheld: float
    italian_tax: float
    net: float
    recoverable: float  # eccedenza rimborsabile dal fisco estero (gia' esclusa dal netto)
    net_if_recovered: float
    effective_rate: float  # 1 - netto / lordo
    effective_rate_if_recovered: float
    note: str


def net_dividend(gross: float, country: str | None, w8ben: bool = True) -> NetDividend:
    """Dividendo lordo -> netto incassato in Italia. Paese sconosciuto: ritenuta estera
    ignota, si applica solo il 26% e la nota lo dice."""
    w = WITHHOLDING.get(country or "")
    if w is None:
        tax = gross * ITALIAN_RATE
        return NetDividend(
            country=country,
            gross=gross,
            foreign_withheld=0.0,
            italian_tax=tax,
            net=gross - tax,
            recoverable=0.0,
            net_if_recovered=gross - tax,
            effective_rate=ITALIAN_RATE,
            effective_rate_if_recovered=ITALIAN_RATE,
            note="ritenuta estera non in tabella: calcolato solo il 26% italiano",
        )
    applied = w.reduced if (w.country == "US" and w8ben) else w.statutory
    withheld = gross * applied
    tax = (gross - withheld) * ITALIAN_RATE
    net = gross - withheld - tax
    best = gross * w.reduced
    best_net = gross - best - (gross - best) * ITALIAN_RATE
    return NetDividend(
        country=w.country,
        gross=gross,
        foreign_withheld=withheld,
        italian_tax=tax,
        net=net,
        recoverable=withheld - best,
        net_if_recovered=best_net,
        effective_rate=1 - net / gross if gross else 0.0,
        effective_rate_if_recovered=1 - best_net / gross if gross else 0.0,
        note=w.how
        if withheld > best
        else ("W-8BEN applicato" if w.country == "US" else "aliquota gia' minima"),
    )


def country_of(isin: str | None, currency: str, has_cik: bool) -> str | None:
    """Paese della societa' dal prefisso ISIN; senza ISIN, una societa' con CIK della SEC e
    prezzi in dollari e' trattata come americana."""
    if isin and len(isin) >= 2:
        return isin[:2].upper()
    if has_cik and currency == "USD":
        return "US"
    return None
