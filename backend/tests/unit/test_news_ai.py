"""Classificazione AI delle notizie (ADR 0038): scelta, righe registrate, tono per seduta."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from iip.ai.llm import HAIKU, Reply, Usage, _params, cost_usd
from iip.ai.news_ai import label_rows, make_request, messages_for
from iip.analysis.news_impact import tone_reading
from iip.config import Settings
from iip.core.periods import NEW_YORK
from iip.core.provenance import Nature, Provenance
from iip.dal.news import NewsItem, NewsKind
from iip.engines.news.dedup import group_stories
from iip.engines.news.impact import GroupSummary
from iip.engines.news.selection import Label, key_of, mentions, pick_for_labeling, tone_days
from iip.engines.news.sessions import exchange_for

NOW = datetime(2026, 12, 14, 22, 0, tzinfo=UTC)


def item(
    headline: str, when: datetime, ref: str, kind: NewsKind = NewsKind.NEWS, source: str = "finnhub"
) -> NewsItem:
    return NewsItem(
        instrument="AAPL",
        kind=kind,
        published_at=when,
        headline=headline,
        summary="Testo della notizia " * 30,
        publisher="Reuters",
        categories=["8-K:2.02"] if kind is NewsKind.OFFICIAL else [],
        provenance=Provenance(
            source_id=source,
            source_ref=ref,
            nature=Nature.OFFICIAL if kind is NewsKind.OFFICIAL else Nature.OBSERVED,
            known_at=when,
            retrieved_at=NOW,
        ),
    )


def test_mentions_whole_word() -> None:
    assert mentions("Why $AAPL is rising", "AAPL")
    assert mentions("AAPL, MSFT lead gains", "AAPL")
    assert not mentions("AAPLX fund", "AAPL")
    assert not mentions("anything", "")


def test_pick_only_recent_headlines_not_done_capped() -> None:
    h = timedelta(hours=1)
    items = [
        item("Old story about iPhone", NOW - timedelta(days=10), "old"),
        item("8-K results", NOW - 2 * h, "8k", NewsKind.OFFICIAL, "sec_filings"),
        item("Apple wins big contract with carrier", NOW - 5 * h, "a1"),
        item("Apple wins big contract with carrier today", NOW - 4 * h, "a2", source="yahoo_news"),
        item("Market wrap: stocks mixed", NOW - 3 * h, "m1"),
        item("AAPL options activity", NOW - 6 * h, "o1"),
        item("Already classified headline", NOW - 1 * h, "done"),
    ]
    stories = group_stories(items)
    picked = pick_for_labeling(stories, {("finnhub", "done")}, NOW, 3, 10, "AAPL")
    refs = [key_of(n)[1] for n in picked]
    # storia ripresa da due fonti prima, poi quella col simbolo, poi la piu' recente
    assert refs == ["a1", "o1", "m1"]
    assert len(pick_for_labeling(stories, set(), NOW, 3, 2, "AAPL")) == 2


def test_tone_days_skip_mixed_price_and_low_relevance() -> None:
    sessions = [date(2026, 12, d) for d in (7, 8, 9, 10, 11)]
    at = datetime(2026, 12, 8, 11, 0, tzinfo=NEW_YORK)
    items = [
        item("Apple beats on services", at, "p1"),
        item("Apple faces EU fine over app store", at.replace(day=9), "n1"),
        item("Apple suppliers report strong orders", at.replace(day=9), "p2"),
        item("Apple shares jump 4%", at.replace(day=10), "x1"),
        item("Apple mentioned in list", at.replace(day=11), "l1"),
    ]
    labels = {
        ("finnhub", "p1"): Label("si", "risultati", "positivo", "alta"),
        ("finnhub", "n1"): Label("si", "legale", "negativo", "alta"),
        ("finnhub", "p2"): Label("si", "prodotti", "positivo", "media"),
        ("finnhub", "x1"): Label("si", "prezzo", "positivo", "alta"),
        ("finnhub", "l1"): Label("in_parte", "altro", "positivo", "bassa"),
    }
    days = tone_days(group_stories(items), labels, sessions, exchange_for("USD"))
    assert [(d.session, d.tone) for d in days] == [(date(2026, 12, 8), "positivo")]


def test_label_rows_parse_missing_and_cost_split() -> None:
    it = {"instrument": "AAPL", "keys": [["finnhub", "1"], ["finnhub", "2"], ["yahoo_news", "3"]]}
    usage = Usage(input_tokens=1001, output_tokens=120)
    out = {
        "notizie": [
            {"n": 1, "riguarda": "si", "argomento": "prodotti", "tono": "positivo",
             "rilevanza": "media"},
            {"n": 3, "riguarda": "no", "argomento": "settore", "tono": "neutro",
             "rilevanza": "bassa"},
            {"n": 9, "riguarda": "si", "argomento": "altro", "tono": "neutro",
             "rilevanza": "bassa"},
        ]
    }  # fmt: skip
    reply = Reply(output=out, stop_reason="end_turn", model=HAIKU, usage=usage)
    rows = label_rows(it, reply, NOW, "blocco", batch=True, batch_id=7)
    assert [r.status for r in rows] == ["ok", "error", "ok"]
    assert rows[0].topic == "prodotti" and rows[0].tone == "positivo"
    assert rows[2].source_id == "yahoo_news" and rows[2].about == "no"
    assert sum(r.input_tokens for r in rows) == 1001
    total = cost_usd(HAIKU, usage, batch=True)
    assert abs(sum(r.cost_usd for r in rows) - total) < Decimal("0.000003")

    refused = Reply(output=None, stop_reason="refusal", model=HAIKU, usage=Usage())
    assert {r.status for r in label_rows(it, refused, NOW, "subito", batch=False)} == {"refused"}


def test_request_is_small_and_without_thinking() -> None:
    items = [item("Apple wins contract", NOW, "1")]
    req = make_request(Settings(), messages_for("AAPL", items), 1)
    assert req.model == HAIKU and req.max_tokens == 240
    params = _params(req, immediate=False)
    assert params["thinking"] == {"type": "disabled"}
    text = req.messages[0]["content"]
    assert "Societa': AAPL" in text and "1. [2026-12-14] Reuters: Apple wins contract" in text
    assert len(text) < 450  # riassunto tagliato


def summary(events: int, car: float, p: float | None) -> GroupSummary:
    return GroupSummary(
        events=events,
        mean_abs_ar0=0.01,
        median_abs_ar0=0.01,
        mean_abs_z0=1.0,
        times_normal=1.2,
        magnitude_p=0.2,
        significant_share=0.1,
        mean_car={"due_giorni": car},
        direction_t=2.5,
        direction_p=p,
        continuation=None,
        continuation_p=None,
        mean_volume_ratio=None,
    )


def test_tone_reading() -> None:
    assert "troppo poche" in tone_reading("Positive", summary(3, 0.01, None))
    text = tone_reading("Positive", summary(40, 0.012, 0.01))
    assert "sale in media del 1,2%" in text and "significativa)" in text
    assert "scende" in tone_reading("Negative", summary(40, -0.02, 0.3))
