"""Le cinque domande e la modalita' consigliata (ADR 0055). Motore puro.

Le regole sono fissate in anticipo e scritte qui sotto, cosi' chi legge sa sempre perche'
una modalita' viene consigliata:

1. orizzonte sotto i 5 anni o calo sopportabile sotto il 25% -> **Prudente**: le azioni
   mondiali hanno perso circa la meta' del valore nel 2008-2009 e un terzo nel 2020, un
   portafoglio di sole azioni non e' adatto;
2. tempo minimo (5 minuti al mese) -> **Pilota automatico**;
3. interesse per le singole aziende e almeno un'ora al mese -> **Cacciatore di occasioni**
   (sempre come satellite accanto all'ETF mondiale);
4. calo sopportabile del 50%, almeno 10 anni, almeno un'ora al mese e strategia a fattori
   promossa dalle prove -> **Fattori sistematici**;
5. altrimenti -> **Nucleo + satellite** (scelta predefinita approvata il 2026-12-17).

La Prudente adatta la quota di azioni al calo sopportabile (25%, 45% o 60%).
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

PROFILE_VERSION = "1.0"


class Goal(StrEnum):
    PENSIONE = "pensione"
    CASA = "casa"
    FIGLI = "figli"
    CRESCITA = "crescita"
    ALTRO = "altro"


class Time(StrEnum):
    MINIMO = "minimo"  # 5 minuti al mese
    POCO = "poco"  # 15 minuti
    MEDIO = "medio"  # un'ora
    MOLTO = "molto"  # due ore o piu'


TIME_LABELS = {
    Time.MINIMO: "5 minuti al mese",
    Time.POCO: "15 minuti al mese",
    Time.MEDIO: "un'ora al mese",
    Time.MOLTO: "due ore o piu' al mese",
}


class Mode(StrEnum):
    PILOTA = "pilota"
    NUCLEO = "nucleo_satellite"
    FATTORI = "fattori"
    CACCIATORE = "cacciatore"
    PRUDENTE = "prudente"


class Profile(BaseModel):
    model_config = ConfigDict(frozen=True)

    obiettivo: Goal = Goal.CRESCITA
    anni: int = Field(ge=1, le=50)
    calo_massimo: float = Field(ge=0.0, le=1.0)  # calo in un anno che si sopporta senza vendere
    tempo: Time = Time.POCO
    aziende: bool = False  # ti piace studiare le singole aziende?
    iniziale_eur: float = Field(default=0.0, ge=0)
    mensile_eur: float = Field(default=0.0, ge=0)
    obiettivo_eur: float | None = Field(default=None, gt=0)


# quote di ogni modalita': "mondo", "obbligazioni", "oro" sono prodotti (config/modalita.json);
# "satellite" e' la strategia promossa; "occasioni" sono i titoli da comprare delle schede
SATELLITE_SHARE = 0.25
BASE_SLEEVES: dict[Mode, dict[str, float]] = {
    Mode.PILOTA: {"mondo": 1.0},
    Mode.NUCLEO: {"mondo": 1 - SATELLITE_SHARE, "satellite": SATELLITE_SHARE},
    Mode.FATTORI: {"satellite": 1.0},
    Mode.CACCIATORE: {"mondo": 1 - SATELLITE_SHARE, "occasioni": SATELLITE_SHARE},
    Mode.PRUDENTE: {"mondo": 0.60, "obbligazioni": 0.30, "oro": 0.10},
}
GOLD_PRUDENT = 0.10


def prudent_equity(max_drop: float) -> float:
    """Quota di azioni della Prudente dal calo sopportabile."""
    if max_drop < 0.15:
        return 0.25
    if max_drop < 0.25:
        return 0.45
    return 0.60


def sleeves(mode: Mode, profile: Profile | None = None) -> dict[str, float]:
    if mode == Mode.PRUDENTE and profile is not None:
        eq = prudent_equity(profile.calo_massimo)
        return {"mondo": eq, "obbligazioni": round(1 - eq - GOLD_PRUDENT, 4), "oro": GOLD_PRUDENT}
    return dict(BASE_SLEEVES[mode])


class Suggestion(BaseModel):
    model_config = ConfigDict(frozen=True)

    consigliata: Mode
    motivo: str
    alternative: list[Mode]
    avvisi: list[str]
    versione: str = PROFILE_VERSION


def _enough_time(t: Time) -> bool:
    return t in (Time.MEDIO, Time.MOLTO)


def suggest(p: Profile, factors_promoted: bool) -> Suggestion:
    warnings: list[str] = []
    if p.anni < 5 or p.calo_massimo < 0.25:
        eq = prudent_equity(p.calo_massimo)
        why = (
            f"orizzonte di {p.anni} anni"
            if p.anni < 5
            else f"calo sopportabile del {p.calo_massimo * 100:.0f}%"
        )
        mode, reason = (
            Mode.PRUDENTE,
            f"Con {why} un portafoglio di sole azioni e' troppo rischioso: le azioni mondiali "
            f"hanno perso circa la meta' del valore nel 2008-2009. La Prudente tiene il "
            f"{eq * 100:.0f}% in azioni, il resto in titoli di Stato e oro.",
        )
        if p.calo_massimo < 0.15:
            warnings.append(
                "Anche con poche azioni un calo del 10-15% in un anno e' possibile: per i soldi "
                "che servono entro 2-3 anni e' piu' adatto un conto deposito o titoli di Stato "
                "a scadenza."
            )
    elif p.tempo == Time.MINIMO:
        mode, reason = (
            Mode.PILOTA,
            "Vuoi dedicarci pochissimo tempo: un solo ETF mondiale con versamento mensile ha "
            "fatto meglio di circa 9 fondi attivi su 10 negli ultimi 10-20 anni (S&P SPIVA).",
        )
    elif p.aziende and _enough_time(p.tempo):
        mode, reason = (
            Mode.CACCIATORE,
            "Ti piace studiare le aziende e hai tempo: il 75% resta nell'ETF mondiale e il 25% "
            "va solo sui titoli che la scheda decisionale indica sotto il prezzo di ingresso.",
        )
    elif p.calo_massimo >= 0.5 and p.anni >= 10 and _enough_time(p.tempo) and factors_promoted:
        mode, reason = (
            Mode.FATTORI,
            "Sopporti cali forti, hai un orizzonte lungo e la strategia a fattori ha superato "
            "tutte le prove contro l'S&P 500.",
        )
    else:
        mode, reason = (
            Mode.NUCLEO,
            "Il 75% nell'ETF mondiale ti mette gia' davanti alla maggior parte dei "
            "professionisti; il 25% tenta di battere l'indice solo con una strategia promossa "
            "dalle prove (se nessuna e' promossa resta anche lui nell'ETF mondiale).",
        )
    if p.anni >= 5 and p.calo_massimo >= 0.25 and p.calo_massimo < 0.5 and mode != Mode.PRUDENTE:
        warnings.append(
            f"Hai indicato un calo sopportabile del {p.calo_massimo * 100:.0f}%: un ETF mondiale "
            "ha perso circa la meta' nel 2008-2009. Se in un crollo venderesti, scegli la "
            "Prudente."
        )
    order = [Mode.NUCLEO, Mode.PILOTA, Mode.PRUDENTE, Mode.CACCIATORE, Mode.FATTORI]
    alternatives = [m for m in order if m != mode]
    return Suggestion(consigliata=mode, motivo=reason, alternative=alternatives, avvisi=warnings)
