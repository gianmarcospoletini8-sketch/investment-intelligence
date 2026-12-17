"""Controllo di qualita' dei testi AI (ADR 0059)."""

from __future__ import annotations

from iip.engines.ai_quality import TextOutcome, pair_stats, reference, verdict

S, H = "claude-sonnet-5-5", "claude-haiku-5-5"


def _o(model: str, n: int, removed: int = 0, failed: int = 0, score: float | None = None,
       production: bool = True, version: str = "v1") -> list[TextOutcome]:  # fmt: skip
    return [
        TextOutcome(
            model=model,
            prompt_version=version,
            failed=i < failed,
            checked=10,
            removed=removed,
            score=score,
            production=production,
        )  # fmt: skip
        for i in range(n)
    ]


def test_pair_stats_and_reference() -> None:
    stats = pair_stats(_o(S, 20, removed=1) + _o(H, 10, removed=2, production=False, score=3))
    s, h = stats[(S, "v1")], stats[(H, "v1")]
    assert s.texts == 20 and s.removed_share == 0.1 and s.avg_score is None
    assert h.production_texts == 0 and h.avg_score == 3 and h.rated == 10
    assert reference(stats, (H, "v1")) == s
    assert reference(stats, (S, "v1")) is None  # Haiku solo in prova: non e' riferimento


def test_verdicts() -> None:
    ref = pair_stats(_o(S, 20, removed=1, score=4))[(S, "v1")]
    good = pair_stats(_o(H, 10, removed=1, score=3.8))[(H, "v1")]
    assert verdict(good, ref).state == "approvato"
    worse = pair_stats(_o(H, 10, removed=2))[(H, "v1")]  # 20% contro 10%: troppo
    v = verdict(worse, ref)
    assert v.state == "bocciato" and "riferimento" in v.reasons[0]
    low = pair_stats(_o(H, 10, removed=1, score=3))[(H, "v1")]
    assert "voto medio" in verdict(low, ref).reasons[0]
    broken = pair_stats(_o(H, 10, failed=2))[(H, "v1")]
    assert "falliti" in verdict(broken, ref).reasons[0]
    many = pair_stats(_o(H, 10, removed=3))[(H, "v1")]
    assert "massimo 20%" in verdict(many, None).reasons[0]
    few = pair_stats(_o(H, 3))[(H, "v1")]
    assert verdict(few, ref).state == "da_provare"
    assert verdict(few, None).state == "primo"
    assert verdict(None, ref, min_texts=4).reasons == ["0 testi su almeno 4 per giudicare"]
