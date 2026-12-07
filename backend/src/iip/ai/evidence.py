"""Pacchetto di evidenze per l'AI Research Analyst (ADR 0004 e 0010).

Trasforma i risultati gia' calcolati e salvati in calc_run in un elenco di evidenze, ognuna
con un identificativo, il valore, il testo gia' formattato da citare, la natura del dato e
la fonte. Claude riceve solo questo: non vede il database, non calcola, non cerca altrove.

Le funzioni sono pure (dizionari in ingresso, modelli in uscita) per poterle verificare
senza database.
"""

from __future__ import annotations

import json
import re
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict

from iip.ai.schema import Livello
from iip.core.provenance import Nature

PACK_VERSION = "1"
TERMINAL_SHARE_LIMIT = 0.75
_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")


class Kind(StrEnum):
    PERCENT = "percent"  # rapporto: 0.084 -> "8,4%"
    MONEY = "money"  # importo per azione: 182.351 -> "182,35 USD"
    AMOUNT = "amount"  # importo grande: 3.9e11 -> "391,04 mld USD"
    COUNT = "count"  # numero di azioni
    NUMBER = "number"  # es. beta: "1,12"
    MULTIPLE = "multiple"  # es. P/E: "24,3x"
    TEXT = "text"  # avvisi e motivazioni, senza valore numerico proprio


class Category(StrEnum):
    """Come va presentata l'evidenza: un dato, un calcolo della piattaforma o un'ipotesi."""

    DATO = "dato"
    CALCOLO = "calcolo"
    IPOTESI = "ipotesi"


def category_of(nature: Nature) -> Category:
    if nature in (Nature.OFFICIAL, Nature.OBSERVED):
        return Category.DATO
    if nature is Nature.DERIVED:
        return Category.CALCOLO
    return Category.IPOTESI  # assumption, estimate, forecast


class Evidence(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    label: str
    value: float | None
    kind: Kind
    text: str  # come va citato, esattamente
    nature: Nature
    category: Category
    source: str
    calc_run_id: int

    def number_tokens(self) -> set[str]:
        return set(_DIGITS.findall(self.text)) | set(_DIGITS.findall(self.label))


class EvidencePack(BaseModel):
    model_config = ConfigDict(frozen=True)

    version: str = PACK_VERSION
    instrument: str
    subject: str | None
    currency: str
    as_of: str
    fiscal_year_end: str | None
    calc_run_ids: tuple[int, ...]
    evidence: tuple[Evidence, ...]
    confidence_ceiling: Livello  # calcolato qui, non da Claude
    confidence_reasons: tuple[str, ...]

    def by_id(self) -> dict[str, Evidence]:
        return {e.id: e for e in self.evidence}

    def for_prompt(self) -> str:
        """JSON compatto e deterministico per il messaggio a Claude."""
        payload = {
            "titolo": self.instrument,
            "emittente": self.subject,
            "valuta": self.currency,
            "dati_noti_al": self.as_of,
            "ultimo_esercizio": self.fiscal_year_end,
            "confidenza_massima": self.confidence_ceiling,
            "motivi_confidenza": list(self.confidence_reasons),
            "evidenze": [
                {
                    "id": e.id,
                    "descrizione": e.label,
                    "testo": e.text,
                    "categoria": e.category.value,
                    "fonte": e.source,
                }
                for e in self.evidence
            ],
        }
        return json.dumps(payload, ensure_ascii=False, indent=1)


# --- formattazione all'italiana -------------------------------------------------------


def _it(x: float, decimals: int) -> str:
    """1234567.891 -> '1.234.567,89' (separatori italiani)."""
    return f"{x:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def fmt(value: float, kind: Kind, currency: str | None = None) -> str:
    if kind is Kind.PERCENT:
        return f"{_it(value * 100, 1)}%"
    if kind is Kind.MONEY:
        return f"{_it(value, 2)} {currency}".strip()
    if kind is Kind.AMOUNT or kind is Kind.COUNT:
        suffix = f" {currency}" if kind is Kind.AMOUNT and currency else ""
        a = abs(value)
        if a >= 1e9:
            return f"{_it(value / 1e9, 2)} mld{suffix}"
        if a >= 1e6:
            return f"{_it(value / 1e6, 2)} mln{suffix}"
        return f"{_it(value, 0)}{suffix}"
    if kind is Kind.MULTIPLE:
        return f"{_it(value, 1)}x"
    return _it(value, 2)


# --- costruzione ------------------------------------------------------------------------

# nome dell'input della valutazione -> (descrizione, tipo)
INPUT_LABELS: dict[str, tuple[str, Kind]] = {
    "prezzo": ("Prezzo di mercato per azione", Kind.MONEY),
    "ricavi": ("Ricavi dell'ultimo esercizio", Kind.AMOUNT),
    "debito_netto": ("Debito netto (esclusi i leasing)", Kind.AMOUNT),
    "azioni": ("Azioni diluite", Kind.COUNT),
    "capitalizzazione": ("Capitalizzazione di mercato", Kind.AMOUNT),
    "tasso_privo_di_rischio": ("Tasso privo di rischio (annuo effettivo)", Kind.PERCENT),
    "beta": ("Beta", Kind.NUMBER),
    "aliquota": ("Aliquota fiscale", Kind.PERCENT),
    "dividendo_per_azione": ("Dividendo per azione (ultimi 12 mesi)", Kind.MONEY),
    "crescita_dividendi_primo_stadio": ("Crescita dei dividendi, primo stadio", Kind.PERCENT),
}
SCENARIO_LABEL = {"bear": "Bear", "base": "Base", "bull": "Bull"}
MULTIPLE_LABEL = {
    "p_e": "P/E",
    "p_b": "P/B",
    "p_fcf": "P/FCF",
    "ev_ebitda": "EV/EBITDA",
    "ev_sales": "EV/Vendite",
}


class _Builder:
    def __init__(self, run_id: int, currency: str) -> None:
        self.run_id, self.ccy = run_id, currency
        self.items: list[Evidence] = []

    def add(
        self,
        id_: str,
        label: str,
        value: float | None,
        kind: Kind,
        nature: Nature,
        source: str,
        text: str | None = None,
    ) -> None:
        if value is None and text is None:
            return
        if text is None:
            assert value is not None  # noqa: S101 - garantito dal ramo precedente
            text = fmt(value, kind, self.ccy if kind in (Kind.MONEY, Kind.AMOUNT) else None)
        self.items.append(
            Evidence(
                id=id_,
                label=label,
                value=value,
                kind=kind,
                text=text,
                nature=nature,
                category=category_of(nature),
                source=source,
                calc_run_id=self.run_id,
            )
        )


def _valuation(b: _Builder, out: dict[str, Any]) -> None:
    run = b.run_id
    for name, inp in out.get("inputs", {}).items():
        if name.startswith("cambio_"):
            label, kind = (
                f"Cambio BCE {name.removeprefix('cambio_').replace('_', '/')}",
                Kind.NUMBER,
            )
        else:
            label, kind = INPUT_LABELS.get(name, (name.replace("_", " "), Kind.NUMBER))
        src = inp["source"] + (f" ({inp['note']})" if inp.get("note") else "")
        b.add(f"input.{name}", label, inp["value"], kind, Nature(inp["nature"]), src)

    w = out["wacc"]
    calc = f"calcolo {run}"
    wi = w.get("inputs", {})
    for key, label in (
        ("equity_risk_premium", "Premio per il rischio azionario"),
        ("pre_tax_cost_of_debt", "Costo del debito prima delle imposte"),
    ):
        if key in wi:
            i = wi[key]
            src = i["source"] + (f" ({i['note']})" if i.get("note") else "")
            b.add(f"wacc.{key}", label, i["value"], Kind.PERCENT, Nature(i["nature"]), src)
    b.add(
        "wacc.costo_capitale",
        "Costo del capitale proprio (CAPM)",
        w["cost_of_equity"],
        Kind.PERCENT,
        Nature.DERIVED,
        calc,
    )
    b.add("wacc.wacc", "WACC", w["wacc"], Kind.PERCENT, Nature.DERIVED, calc)
    b.add(
        "wacc.peso_debito",
        "Peso del debito nel WACC",
        w["weight_debt"],
        Kind.PERCENT,
        Nature.DERIVED,
        calc,
    )

    sc = out["scenarios"]
    for name, res in sc["results"].items():
        lab = SCENARIO_LABEL.get(name, name)
        a = res["assumptions"]
        src_a = f"ipotesi dello scenario {lab}" + (
            f": {a['rationale']}" if a.get("rationale") else ""
        )
        g, m = a["revenue_growth"], a["ebit_margin"]
        b.add(
            f"dcf.{name}.crescita_anno1",
            f"{lab}: crescita dei ricavi, anno 1",
            g[0],
            Kind.PERCENT,
            Nature.ASSUMPTION,
            src_a,
        )
        b.add(
            f"dcf.{name}.crescita_finale",
            f"{lab}: crescita dei ricavi, ultimo anno esplicito",
            g[-1],
            Kind.PERCENT,
            Nature.ASSUMPTION,
            src_a,
        )
        b.add(
            f"dcf.{name}.margine_anno1",
            f"{lab}: margine EBIT, anno 1",
            m[0],
            Kind.PERCENT,
            Nature.ASSUMPTION,
            src_a,
        )
        b.add(
            f"dcf.{name}.margine_finale",
            f"{lab}: margine EBIT, ultimo anno esplicito",
            m[-1],
            Kind.PERCENT,
            Nature.ASSUMPTION,
            src_a,
        )
        b.add(
            f"dcf.{name}.crescita_terminale",
            f"{lab}: crescita perpetua",
            a["terminal_growth"],
            Kind.PERCENT,
            Nature.ASSUMPTION,
            src_a,
        )
        # Calcoli salvati prima di ADR 0012 non hanno il ROIC terminale: era uguale al WACC.
        roic_t = a.get("terminal_roic")
        b.add(
            f"dcf.{name}.roic_terminale",
            f"{lab}: ROIC terminale (rendimento del capitale reinvestito dopo l'orizzonte)",
            roic_t if roic_t is not None else a["wacc"],
            Kind.PERCENT,
            Nature.ASSUMPTION,
            src_a,
        )
        b.add(
            f"dcf.{name}.wacc",
            f"{lab}: WACC usato",
            a["wacc"],
            Kind.PERCENT,
            Nature.ASSUMPTION,
            src_a,
        )
        dcf_src = f"DCF FCFF, calcolo {run}, scenario {lab}"
        b.add(
            f"dcf.{name}.valore_per_azione",
            f"{lab}: valore per azione (DCF)",
            res["value_per_share"],
            Kind.MONEY,
            Nature.DERIVED,
            dcf_src,
        )
        b.add(
            f"dcf.{name}.valore_impresa",
            f"{lab}: valore d'impresa",
            res["enterprise_value"],
            Kind.AMOUNT,
            Nature.DERIVED,
            dcf_src,
        )
        b.add(
            f"dcf.{name}.quota_terminale",
            f"{lab}: quota del valore dovuta al valore terminale",
            res["terminal_share"],
            Kind.PERCENT,
            Nature.DERIVED,
            dcf_src,
        )
        if name in sc.get("upside", {}):
            b.add(
                f"dcf.{name}.scostamento",
                f"{lab}: differenza tra valore e prezzo",
                sc["upside"][name],
                Kind.PERCENT,
                Nature.DERIVED,
                dcf_src,
            )
    if sc.get("expected_value_per_share") is not None:
        b.add(
            "dcf.valore_atteso",
            "Valore per azione ponderato per le probabilita' degli scenari",
            sc["expected_value_per_share"],
            Kind.MONEY,
            Nature.DERIVED,
            calc,
        )
    if out.get("implied_revenue_growth") is not None:
        b.add(
            "dcf_inverso.crescita_implicita",
            "DCF inverso: crescita costante dei ricavi implicita nel prezzo",
            out["implied_revenue_growth"],
            Kind.PERCENT,
            Nature.DERIVED,
            f"DCF inverso, calcolo {run}, altre ipotesi dello scenario Base",
        )
    mkt = out.get("market_implied") or {}
    implied_src = f"DCF inverso, calcolo {run}, una ipotesi alla volta nello scenario Base"
    for key, ev_id, label in (
        ("ebit_margin", "mercato.margine_implicito", "Margine EBIT costante implicito nel prezzo"),
        ("wacc", "mercato.wacc_implicito", "WACC (rendimento atteso) implicito nel prezzo"),
    ):
        if mkt.get(key) is not None:
            b.add(ev_id, label, mkt[key], Kind.PERCENT, Nature.DERIVED, implied_src)
    grid = [v for row in out.get("sensitivity", {}).get("grid", []) for v in row if v is not None]
    if grid:
        sens = f"sensitivita' WACC x crescita perpetua, calcolo {run}"
        b.add(
            "sensitivita.minimo",
            "Sensitivita': valore per azione minimo della griglia",
            min(grid),
            Kind.MONEY,
            Nature.DERIVED,
            sens,
        )
        b.add(
            "sensitivita.massimo",
            "Sensitivita': valore per azione massimo della griglia",
            max(grid),
            Kind.MONEY,
            Nature.DERIVED,
            sens,
        )
    ddm = out.get("ddm")
    if ddm:
        b.add(
            "ddm.valore_per_azione",
            f"DDM ({ddm['model']}): valore per azione",
            ddm["value_per_share"],
            Kind.MONEY,
            Nature.DERIVED,
            f"DDM, calcolo {run}",
        )
    elif out.get("ddm_reason"):
        b.add(
            "ddm.motivo",
            "DDM non calcolato",
            None,
            Kind.TEXT,
            Nature.DERIVED,
            f"calcolo {run}",
            text=out["ddm_reason"],
        )
    for n, w_text in enumerate(out.get("warnings", []), 1):
        b.add(
            f"avviso.{n}",
            "Avviso del calcolo",
            None,
            Kind.TEXT,
            Nature.DERIVED,
            f"calcolo {run}",
            text=w_text,
        )


def _comparables(b: _Builder, out: dict[str, Any]) -> None:
    run = b.run_id
    src = f"multipli, calcolo {run}"
    target = out["target"]
    for m, mv in target.get("values", {}).items():
        lab = MULTIPLE_LABEL.get(m, m)
        b.add(
            f"multipli.{m}.titolo",
            f"{lab} del titolo",
            mv.get("value"),
            Kind.MULTIPLE,
            Nature.DERIVED,
            src,
        )
    for m, st in out.get("stats", {}).items():
        lab = MULTIPLE_LABEL.get(m, m)
        b.add(
            f"multipli.{m}.mediana",
            f"{lab}: mediana dei concorrenti ({st['n']} societa')",
            st.get("median"),
            Kind.MULTIPLE,
            Nature.DERIVED,
            src,
        )
    for m, iv in out.get("implied", {}).items():
        lab = MULTIPLE_LABEL.get(m, m)
        b.add(
            f"multipli.{m}.valore_implicito",
            f"{lab}: valore per azione alla mediana",
            iv.get("mid"),
            Kind.MONEY,
            Nature.DERIVED,
            src,
        )
    for m, up in out.get("upside_at_median", {}).items():
        lab = MULTIPLE_LABEL.get(m, m)
        b.add(
            f"multipli.{m}.scostamento",
            f"{lab}: differenza tra valore alla mediana e prezzo",
            up,
            Kind.PERCENT,
            Nature.DERIVED,
            src,
        )
    for n, w_text in enumerate(out.get("warnings", []), 1):
        b.add(
            f"multipli.avviso.{n}",
            "Avviso del confronto",
            None,
            Kind.TEXT,
            Nature.DERIVED,
            src,
            text=w_text,
        )


def confidence_ceiling(
    evidence: list[Evidence], valuation: dict[str, Any]
) -> tuple[Livello, list[str]]:
    """Livello massimo di confidenza consentito, da regole documentate (ADR 0010).

    Ogni problema conta 1: un input chiave che e' un'ipotesi invece di un dato (beta,
    aliquota, costo del debito), ogni avviso del calcolo, un valore terminale oltre il 75%
    del valore d'impresa nello scenario Base, l'assenza del DCF inverso.
    0 problemi: alta; 1-2: media; 3 o piu': bassa.
    """
    reasons: list[str] = []
    for e in evidence:
        if e.id in ("input.beta", "input.aliquota", "wacc.pre_tax_cost_of_debt") and (
            e.category is Category.IPOTESI
        ):
            reasons.append(f"{e.label}: ipotesi, non dato osservato")
    reasons += [f"avviso: {w}" for w in valuation.get("warnings", [])]
    base = valuation.get("scenarios", {}).get("results", {}).get("base")
    if base and base.get("terminal_share", 0) > TERMINAL_SHARE_LIMIT:
        reasons.append("scenario Base: oltre il 75% del valore viene dal valore terminale")
    if valuation.get("implied_revenue_growth") is None:
        reasons.append("DCF inverso non risolto")
    level: Livello = "alta" if not reasons else ("media" if len(reasons) <= 2 else "bassa")
    return level, reasons


def build_pack(
    valuation: dict[str, Any],
    valuation_run_id: int,
    comparables: dict[str, Any] | None = None,
    comparables_run_id: int | None = None,
) -> EvidencePack:
    """Pacchetto dalla valutazione (obbligatoria) e dai multipli (facoltativi)."""
    ccy = valuation["currency"]
    b = _Builder(valuation_run_id, ccy)
    if valuation.get("fiscal_year_end"):
        b.add(
            "contesto.esercizio",
            "Data di chiusura dell'ultimo esercizio usato",
            None,
            Kind.TEXT,
            Nature.OFFICIAL,
            "bilancio",
            text=valuation["fiscal_year_end"],
        )
    _valuation(b, valuation)
    run_ids = [valuation_run_id]
    if comparables is not None and comparables_run_id is not None:
        cb = _Builder(comparables_run_id, comparables["target"].get("currency", ccy))
        _comparables(cb, comparables)
        b.items += cb.items
        run_ids.append(comparables_run_id)
    level, reasons = confidence_ceiling(b.items, valuation)
    req = valuation.get("request", {})
    return EvidencePack(
        instrument=req.get("instrument", ""),
        subject=req.get("subject"),
        currency=ccy,
        as_of=str(req.get("as_of", "")),
        fiscal_year_end=valuation.get("fiscal_year_end"),
        calc_run_ids=tuple(run_ids),
        evidence=tuple(b.items),
        confidence_ceiling=level,
        confidence_reasons=tuple(reasons),
    )
