# ruff: noqa: E501  (HTML di prova su righe lunghe)
"""Nuovi rischi nel 10-K (ADR 0072): testo dall'HTML, sezione 1A, confronto."""

from __future__ import annotations

from iip.ai import risks_ai
from iip.dal.adapters import sec_risks as sr
from iip.engines.fundamentals import risks as rk

LONG = " ".join(["word"] * 30)

HTML = f"""<html><head><style>p {{color:red}}</style></head><body>
<div>Table of contents</div><p>Item 1A. Risk Factors ..... 12</p><p>Item 1B. Unresolved Staff Comments ..... 20</p>
<p>Item 1A.&nbsp;Risk Factors</p>
<p><b>Competition</b></p>
<p>We face intense competition in all markets where we operate and our margins could decline {LONG}</p>
<p>Short line.</p>
<div>Our supply chain depends on a small number of suppliers in Asia and disruptions could hurt us {LONG}</div>
<p>Item 1B. Unresolved Staff Comments</p><p>None. {LONG}</p></body></html>"""


def test_html_and_section() -> None:
    text = sr.html_text(HTML)
    assert "color:red" not in text and "Item 1A. Risk Factors" in text
    paras = sr.risk_paragraphs(text)
    assert len(paras) == 2 and paras[0].startswith("We face intense competition")
    assert sr.risk_paragraphs("no section here") == []


def test_diff() -> None:
    a = "We face intense competition in all markets and our margins could decline over time"
    b = "Our supply chain depends on a small number of suppliers located in Asia today"
    c = "New export controls on advanced chips could block sales to customers in China now"
    a2 = a.replace("over time", "in the future")  # riformulato: non nuovo
    d = rk.diff([a, b], [a2, c])
    assert d.new == (1,) and d.removed == (1,)
    assert d.words_now == len(a2.split()) + len(c.split())
    assert rk.diff([], [a]).new == (0,)


def test_request_limits() -> None:
    req = risks_ai.risks_request("claude-haiku-5-5", "XYZ", ["x" * 2000] * 20)
    body = req.messages[0]["content"]
    assert body.count('"x') == risks_ai.MAX_PARAGRAPHS and req.thinking == {"type": "disabled"}
