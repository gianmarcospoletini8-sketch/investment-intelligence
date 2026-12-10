"""Taratura storica: misure pure e date (ADR 0031)."""

from datetime import UTC, date, datetime

import pytest

from iip.analysis.calibration import forward_return, level_on, month_ends
from iip.engines.decision.calibration import Observation, calibrate, outcome
from iip.engines.decision.plan import Action


def ob(d: date, iid: str, dist: float | None, exc: float | None, **kw: object) -> Observation:
    x: dict[str, object] = {
        "as_of": d,
        "instrument": iid,
        "action": Action.BUY if dist is not None and dist <= 0 else Action.NO,
        "distance_to_entry": dist,
        "quality": "alta",
        "confidence": "media",
        "judgment": "x",
        "fwd_return": None if exc is None else exc + 0.05,
        "fwd_excess": exc,
    }
    x.update(kw)
    return Observation.model_validate(x)


def test_month_ends() -> None:
    m = month_ends(date(2026, 12, 10), 1)
    assert len(m) == 12
    assert m[0] == datetime(2025, 12, 31, 23, 59, 59, tzinfo=UTC)
    assert m[-1].date() == date(2026, 11, 30)
    assert date(2024, 2, 29) in {x.date() for x in month_ends(date(2024, 3, 5), 1)}


def test_forward_return_uses_last_level_on_or_before() -> None:
    lv = [(date(2024, 1, 2), 100.0), (date(2024, 6, 3), 110.0), (date(2025, 1, 2), 120.0)]
    assert level_on(lv, date(2024, 1, 1)) is None
    assert level_on(lv, date(2024, 7, 1)) == 110.0
    assert forward_return(lv, date(2024, 1, 2)) == pytest.approx(0.1)  # 2025-01-01: ancora 110
    assert forward_return(lv, date(2024, 6, 3)) is None  # 12 mesi non ancora passati


def test_calibrate_counts_quantiles_and_what_if() -> None:
    obs = []
    for i in range(24):
        d = date(2023 + i // 12, i % 12 + 1, 28)
        # titolo A sempre lontano (+50%), titolo B a volte vicino: piu' vicino = meglio dopo
        obs.append(ob(d, "A", 0.50, -0.05))
        dist = -0.05 if i % 4 == 0 else 0.15 if i % 4 == 1 else 0.35
        obs.append(ob(d, "B", dist, 0.20 - dist))
    obs.append(ob(date(2024, 12, 28), "C", None, None, action=Action.NA))
    c = calibrate(obs)
    assert c.months == 24 and c.observations == 49 and c.evaluable == 48
    assert c.by_action == {"Non comprare": 42, "Compra a scaglioni": 6, "Non valutabile": 1}
    assert c.by_instrument["A"]["compra"] == 0
    assert c.by_instrument["B"]["distanza_minima"] == pytest.approx(-0.05)
    assert c.distance_quantiles["mediana"] == pytest.approx(0.425)
    w = {round(x.entry_raised_by, 2): x for x in c.what_if}
    assert w[0.0].buys == 6 and w[0.2].buys == 12 and w[0.4].buys == 24
    assert w[0.0].outcome.mean_excess == pytest.approx(0.25)
    assert c.spearman is not None and c.spearman < 0 and c.spearman_p is not None
    assert any("ha funzionato" in f for f in c.findings)
    assert any("Compra a scaglioni" in f and "6 volte su 48" in f for f in c.findings)


def test_low_quality_never_counts_as_buy_in_what_if() -> None:
    obs = [ob(date(2024, 1, 31), "X", -0.10, 0.1, quality="bassa", action=Action.WATCH)]
    c = calibrate(obs)
    assert all(x.buys == 0 for x in c.what_if)


def test_outcome_and_empty() -> None:
    assert outcome([]).mean_return is None
    c = calibrate([])
    assert c.evaluable == 0 and "non possibile" in c.findings[0]


def _series(iid: str, pes: list[float], fwd: list[float | None], **kw: object) -> list[Observation]:
    out = []
    for k, (pe, exc) in enumerate(zip(pes, fwd, strict=True)):
        d = date(2016 + k // 12, k % 12 + 1, 28)
        out.append(ob(d, iid, 0.5, exc, pe=pe, price=100.0, fcf_yield=None, **kw))
    return out


def test_history_signal_uses_only_past_and_needs_24_months() -> None:
    # P/E 20 per 30 mesi, poi 10 (rendimento degli utili al massimo della sua storia)
    pes = [20.0] * 30 + [10.0] * 6
    obs = _series("A", pes, [0.0] * 36)
    from iip.engines.decision.calibration import signal_flags

    f = signal_flags(obs)["storia"]
    assert f[:24] == [None] * 24  # meno di 24 mesi di storia
    assert f[24:30] == [False] * 6
    assert f[30] is True


def test_cycle_signal_on_average_earnings() -> None:
    from iip.engines.decision.calibration import signal_flags

    # utili/prezzo 1/12 = 8,3% per 40 mesi: sopra il 6% da quando ci sono 36 mesi
    obs = _series("C", [12.0] * 40, [0.0] * 40)
    f = signal_flags(obs)["ciclo"]
    assert f[34] is None and f[35] is True
    low = signal_flags(_series("D", [25.0] * 40, [0.0] * 40))["ciclo"]
    assert low[39] is False


def test_quality_momentum_signal_and_best_choice() -> None:
    obs = []
    for k in range(48):
        d = date(2020 + k // 12, k % 12 + 1, 28)
        # titolo Q: qualita' alta e trend positivo, batte l'indice; R: trend negativo, perde
        obs.append(ob(d, "Q", 0.6, 0.10, quality_score=80.0, momentum=0.2, above_sma200=0.05))
        obs.append(ob(d, "R", 0.6, -0.10, quality_score=80.0, momentum=-0.1, above_sma200=-0.05))
    c = calibrate(obs)
    by = {s.key: s for s in c.signals}
    assert by["qualita_andamento"].buys == 48 and by["qualita_andamento"].stable
    assert by["qualita_andamento"].outcome.mean_excess == pytest.approx(0.10)
    assert by["dcf"].buys == 0
    assert c.best_signal == "qualita_andamento"
    assert any("Qualita' e andamento" in f for f in c.findings)


def test_no_stable_signal() -> None:
    obs = [ob(date(2020, 1 + k % 12, 28), "Z", 0.6, 0.0) for k in range(12)]
    c = calibrate(obs)
    assert c.best_signal is None
    assert any("Nessun segnale" in f for f in c.findings)


def test_exit_flags_follow_zone_and_momentum() -> None:
    from datetime import date as _d

    from iip.engines.decision.calibration import Observation, above_bull_flags, exit_flags
    from iip.engines.decision.plan import Action

    def ob(zone: str | None, mom: float | None) -> Observation:
        return Observation(
            as_of=_d(2020, 1, 31),
            instrument="A",
            action=Action.NO,
            distance_to_entry=0.5,
            quality="alta",
            confidence="alta",
            judgment="x",
            fwd_return=None,
            fwd_excess=None,
            zone=zone,
            momentum=mom,
            above_sma200=0.1 if mom is not None else None,
        )

    obs = [
        ob("prezzo_pieno", 0.1),
        ob("sopra_bull", -0.1),
        ob("zona_ingresso", None),
        ob(None, None),
    ]
    f = exit_flags(obs)
    assert f["dcf"] == [True, True, False, None]
    assert f["qualita_andamento"] == [False, True, None, None]
    assert f["ciclo"] == [None] * 4  # serve la storia degli utili
    assert above_bull_flags(obs) == [False, True, False, None]
