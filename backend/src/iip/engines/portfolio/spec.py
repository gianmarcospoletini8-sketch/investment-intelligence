"""Il file ``portafoglio.json`` (esempio in config/portafoglio_esempio.json; ADR 0019).

Un portafoglio si descrive in uno di due modi:

- ``pesi``: quota del patrimonio per titolo (somma al massimo 1, il resto e' liquidita'),
  con ribilanciamento periodico; a ogni data si opera solo se un peso si discosta
  dall'obiettivo di piu' di ``soglia_scostamento`` (punti di peso);
- ``quantita``: azioni comprate alla prima seduta e poi tenute (nessun ribilanciamento).
  Il capitale iniziale e' il loro controvalore a quella seduta, piu' i costi stimati.

``rischio`` regola le misure della Fase 4.2 (livello del VaR, finestre, lambda EWMA);
``stress`` le prove di stress della Fase 4.3 (shock ipotetici, crisi aggiuntive, soglie di
concentrazione); ``costruzione`` le proposte di pesi della Fase 4.4 (metodi, limiti,
rendimenti attesi dichiarati, ricampionamenti). ``versamenti`` (Fase 4.5) elenca
versamenti (positivi) e prelievi (negativi) in euro per data: il giorno del movimento il
portafoglio torna ai pesi obiettivo; servono a distinguere il rendimento della strategia
(ponderato nel tempo) da quello dell'investitore (ponderato per il denaro).

Il benchmark e' a sua volta un insieme di pesi (es. 60% SPY + 40% EXSA), simulato con le
stesse regole, costi e ribilanciamento del portafoglio.
"""

from __future__ import annotations

import re
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from iip.engines.backtest.costs import CostModel
from iip.engines.backtest.engine import Execution, Rebalance
from iip.engines.backtest.study import ITALIAN_CAPITAL_GAINS_TAX
from iip.engines.portfolio.construction import ConstructionSpec
from iip.engines.portfolio.risk import RiskSpec
from iip.engines.portfolio.stress import StressSpec

WEIGHT_TOLERANCE = 1e-6
MAX_HOLDINGS = 100
MAX_FLOWS = 600


def _check_weights(name: str, w: dict[str, float]) -> None:
    if not w:
        raise ValueError(f"{name}: almeno un titolo")
    if len(w) > MAX_HOLDINGS:
        raise ValueError(f"{name}: al massimo {MAX_HOLDINGS} titoli")
    bad = {k: v for k, v in w.items() if not 0 < v <= 1}
    if bad:
        raise ValueError(f"{name}: ogni peso deve essere tra 0 (escluso) e 1: {bad}")
    total = sum(w.values())
    if total > 1 + WEIGHT_TOLERANCE:
        raise ValueError(f"{name}: somma dei pesi {total:.4f} oltre 1 (niente leva)")


class PortfolioSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    nota: str | None = Field(None, alias="_nota")  # commento libero nel file
    nome: str = Field(min_length=1, max_length=80)
    dal: date
    al: date | None = None
    capitale_iniziale_eur: float = Field(10_000.0, ge=100)
    pesi: dict[str, float] | None = None
    quantita: dict[str, float] | None = None
    ribilanciamento: Rebalance = Rebalance.QUARTERLY
    soglia_scostamento: float = Field(0.05, ge=0, le=0.5)
    benchmark: dict[str, float] | None = None
    esecuzione: Execution = Execution.OPEN
    costi: CostModel = Field(default_factory=CostModel)
    tasse_plusvalenze: bool = False
    rendimento_uscita: float = Field(-0.30, ge=-1, le=0.5)
    soglia_minima_ordine: float = Field(0.01, ge=0, le=0.2)
    confidenza_minima: float = Field(0.5, ge=0, le=1)
    rischio: RiskSpec = Field(default_factory=RiskSpec)
    stress: StressSpec = Field(default_factory=StressSpec)
    costruzione: ConstructionSpec = Field(default_factory=ConstructionSpec)
    versamenti: dict[date, float] | None = None

    @field_validator("nome")
    @classmethod
    def _name(cls, v: str) -> str:
        if not re.fullmatch(r"[\w .\-]+", v):
            raise ValueError("nome: solo lettere, cifre, spazi, punto, trattino e trattino basso")
        return v

    @model_validator(mode="after")
    def _check(self) -> PortfolioSpec:
        if (self.pesi is None) == (self.quantita is None):
            raise ValueError("indicare 'pesi' oppure 'quantita' (uno solo dei due)")
        if self.pesi is not None:
            _check_weights("pesi", self.pesi)
        if self.quantita is not None:
            if not self.quantita or len(self.quantita) > MAX_HOLDINGS:
                raise ValueError(f"quantita: da 1 a {MAX_HOLDINGS} titoli")
            bad = {k: v for k, v in self.quantita.items() if v <= 0}
            if bad:
                raise ValueError(f"quantita: servono numeri positivi: {bad}")
        if self.benchmark is not None:
            _check_weights("benchmark", self.benchmark)
        if self.al is not None and self.al <= self.dal:
            raise ValueError("'al' deve essere successiva a 'dal'")
        if self.versamenti:
            if self.quantita is not None:
                raise ValueError(
                    "versamenti: solo con 'pesi' (con 'quantita' non c'e' un peso a cui "
                    "investire i soldi nuovi)"
                )
            if len(self.versamenti) > MAX_FLOWS:
                raise ValueError(f"versamenti: al massimo {MAX_FLOWS} movimenti")
            bad_days = [d for d in self.versamenti if d <= self.dal or (self.al and d > self.al)]
            if bad_days:
                raise ValueError(
                    f"versamenti: date fuori dal periodo (dopo 'dal', entro 'al'): {bad_days}"
                )
            if any(v == 0 for v in self.versamenti.values()):
                raise ValueError("versamenti: importi diversi da zero")
        return self

    @property
    def holdings(self) -> list[str]:
        return sorted(self.pesi or self.quantita or {})

    @property
    def rebalance(self) -> Rebalance:
        return Rebalance.NONE if self.quantita is not None else self.ribilanciamento

    def cost_model(self) -> CostModel:
        if self.tasse_plusvalenze and self.costi.capital_gains_tax is None:
            return self.costi.model_copy(update={"capital_gains_tax": ITALIAN_CAPITAL_GAINS_TAX})
        return self.costi
