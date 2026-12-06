"""Multipli di mercato e valutazione per confronto con i concorrenti.

- Multipli sul capitale (P/E, P/B, P/FCF): capitalizzazione / grandezza di bilancio.
- Multipli sul valore d'impresa (EV/EBITDA, EV/ricavi): EV = capitalizzazione + debito
  netto + minoranze.
- Un multiplo con denominatore non positivo non e' significativo: resta vuoto con il motivo
  e non entra nelle statistiche dei concorrenti.
- Dei concorrenti si usano mediana e quartili (robusti ai valori estremi), non la media.
- Valore implicito del titolo = grandezza del titolo x multiplo dei concorrenti
  (quartile basso, mediana, quartile alto); per i multipli sull'EV si sottraggono
  debito netto e minoranze.
"""

from __future__ import annotations

from enum import StrEnum
from statistics import median, quantiles

from pydantic import BaseModel, ConfigDict

from iip.engines.fundamentals.concepts import Item
from iip.engines.fundamentals.statements import AnnualStatement

MIN_PEERS = 3


class Multiple(StrEnum):
    PE = "p_e"
    PB = "p_b"
    P_FCF = "p_fcf"
    EV_EBITDA = "ev_ebitda"
    EV_SALES = "ev_sales"


# multiplo -> (voce di bilancio al denominatore, True se sul valore d'impresa)
DEFINITION: dict[Multiple, tuple[Item, bool]] = {
    Multiple.PE: (Item.NET_INCOME, False),
    Multiple.PB: (Item.EQUITY_PARENT, False),
    Multiple.P_FCF: (Item.FREE_CASH_FLOW, False),
    Multiple.EV_EBITDA: (Item.EBITDA, True),
    Multiple.EV_SALES: (Item.REVENUE, True),
}


class MultipleValue(BaseModel):
    model_config = ConfigDict(frozen=True)

    multiple: Multiple
    value: float | None
    reason: str | None = None


class CompanyMultiples(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    fiscal_year_end: str
    currency: str
    price: float
    shares: float
    market_cap: float
    enterprise_value: float | None
    values: dict[Multiple, MultipleValue]


def _claims(stmt: AnnualStatement) -> tuple[float | None, str | None]:
    nd = stmt.get(Item.NET_DEBT)
    if nd is None:
        return None, "manca il debito netto"
    mino = stmt.get(Item.MINORITY_INTEREST)
    return float(nd) + (float(mino) if mino is not None else 0.0), None


def company_multiples(
    name: str, stmt: AnnualStatement, price: float, shares: float
) -> CompanyMultiples:
    """Multipli con prezzo e azioni nella valuta del bilancio."""
    if price <= 0 or shares <= 0:
        raise ValueError("prezzo e azioni devono essere positivi")
    mcap = price * shares
    claims, why_no_ev = _claims(stmt)
    ev = mcap + claims if claims is not None else None
    out: dict[Multiple, MultipleValue] = {}
    for m, (item, on_ev) in DEFINITION.items():
        den = stmt.get(item)
        num = ev if on_ev else mcap
        if num is None:
            out[m] = MultipleValue(multiple=m, value=None, reason=why_no_ev)
        elif den is None:
            out[m] = MultipleValue(multiple=m, value=None, reason=f"manca {item.value}")
        elif den <= 0:
            out[m] = MultipleValue(
                multiple=m, value=None, reason=f"{item.value} non positivo: non significativo"
            )
        else:
            out[m] = MultipleValue(multiple=m, value=num / float(den))
    return CompanyMultiples(
        name=name,
        fiscal_year_end=stmt.fiscal_year_end.isoformat(),
        currency=stmt.currency,
        price=price,
        shares=shares,
        market_cap=mcap,
        enterprise_value=ev,
        values=out,
    )


class PeerStats(BaseModel):
    model_config = ConfigDict(frozen=True)

    multiple: Multiple
    n: int
    q1: float | None
    median: float | None
    q3: float | None
    reason: str | None = None


def peer_stats(peers: list[CompanyMultiples]) -> dict[Multiple, PeerStats]:
    out = {}
    for m in Multiple:
        xs = sorted(v for p in peers if (v := p.values[m].value) is not None)
        if len(xs) < MIN_PEERS:
            out[m] = PeerStats(
                multiple=m,
                n=len(xs),
                q1=None,
                median=None,
                q3=None,
                reason=f"servono almeno {MIN_PEERS} concorrenti con il multiplo significativo",
            )
            continue
        q1, _, q3 = quantiles(xs, n=4, method="inclusive")
        out[m] = PeerStats(multiple=m, n=len(xs), q1=q1, median=median(xs), q3=q3)
    return out


class ImpliedValue(BaseModel):
    model_config = ConfigDict(frozen=True)

    multiple: Multiple
    low: float | None  # per azione, al primo quartile dei concorrenti
    mid: float | None  # alla mediana
    high: float | None  # al terzo quartile
    reason: str | None = None


def implied_values(
    target: AnnualStatement, shares: float, stats: dict[Multiple, PeerStats]
) -> dict[Multiple, ImpliedValue]:
    out = {}
    claims, why = _claims(target)
    for m, (item, on_ev) in DEFINITION.items():
        st = stats[m]
        base = target.get(item)
        reason = st.reason
        if reason is None and base is None:
            reason = f"manca {item.value} del titolo"
        elif reason is None and base is not None and base <= 0:
            reason = f"{item.value} del titolo non positivo"
        elif reason is None and on_ev and claims is None:
            reason = why
        if reason is not None:
            out[m] = ImpliedValue(multiple=m, low=None, mid=None, high=None, reason=reason)
            continue
        assert base is not None and st.q1 is not None and st.median is not None
        assert st.q3 is not None

        def per_share(mult: float, base: float = float(base), on_ev: bool = on_ev) -> float:
            debt_like = (claims or 0.0) if on_ev else 0.0
            equity = base * mult - debt_like
            return equity / shares

        out[m] = ImpliedValue(
            multiple=m, low=per_share(st.q1), mid=per_share(st.median), high=per_share(st.q3)
        )
    return out
