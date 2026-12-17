from iip.engines.search import normalize, score, search

ROWS = [
    {
        "id": "ENI",
        "nome": "Eni S.p.A.",
        "isin": "IT0003132476",
        "simboli": ["ENI.MI"],
        "in_watchlist": True,
        "dati_al": "2026-12-16",
    },
    {"id": "AAPL", "nome": "Apple Inc.", "in_watchlist": True, "dati_al": "2026-12-16"},
    {"id": "APA", "nome": "APA Corp", "in_watchlist": False, "dati_al": "2026-12-16"},
    {"id": "SAP", "nome": "SAP SE", "isin": "DE0007164600", "in_watchlist": True, "dati_al": None},
    {"id": "LVMH", "nome": "LVMH Moët Hennessy", "in_watchlist": False, "dati_al": None},
    {"id": "MSFT", "nome": "Microsoft Corp", "in_watchlist": True, "dati_al": "2026-12-16"},
]


def ids(q: str) -> list[str]:
    return [r["id"] for r in search(q, ROWS)]


def test_normalize() -> None:
    assert normalize("  Moët   Hennessy ") == "moet hennessy"
    assert normalize(None) == ""


def test_exact_ticker_first() -> None:
    assert ids("apa")[0] == "APA"
    assert ids("AAPL") == ["AAPL"]


def test_prefix_watchlist_first() -> None:
    # AAPL (watchlist) prima di APA (non in watchlist) a pari punteggio di prefisso "a"
    assert ids("a")[:2] == ["AAPL", "APA"]


def test_isin_and_source_symbol() -> None:
    assert ids("it0003132476") == ["ENI"]
    assert ids("ENI.MI") == ["ENI"]


def test_name_word_and_accents() -> None:
    assert ids("moet") == ["LVMH"]
    assert ids("hennessy") == ["LVMH"]
    assert ids("micro") == ["MSFT"]
    assert ids("soft") == ["MSFT"]  # contenuto nel nome


def test_no_match_and_empty() -> None:
    assert ids("zzz") == []
    assert ids("   ") == []


def test_score_order_and_limit() -> None:
    assert score("eni", ROWS[0]) == 0
    assert score("e", ROWS[0]) == 1
    assert len(search("a", ROWS, limit=2)) == 2
    assert search("a", ROWS, limit=2)[0]["punteggio"] == 1
