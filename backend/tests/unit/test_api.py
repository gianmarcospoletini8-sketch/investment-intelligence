from fastapi.testclient import TestClient

from iip.api.main import app

client = TestClient(app)


def test_health() -> None:
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_sources_declare_license_and_tier() -> None:
    body = client.get("/api/v1/sources").json()
    ids = {s["source_id"]: s for s in body}
    assert set(ids) == {
        "sec_edgar",
        "sec_listings",
        "xbrl_filings",
        "esma_firds",
        "fred",
        "ecb_exr",
        "ecb_yc",
        "tiingo",
        "stooq",
        "yfinance",
        "sec_filings",
        "finnhub",
        "yahoo_news",
    }
    assert ids["yfinance"]["tier"] == "unofficial"
    assert ids["tiingo"]["license"] == "personal"
    assert ids["sec_edgar"]["tier"] == "official"


def test_no_dependency_leaks_into_query() -> None:
    """Un alias di dipendenza definito dopo l'endpoint diventa un parametro di query
    obbligatorio e l'endpoint risponde sempre 422 (successo con l'AI di N6)."""
    from iip.api import main

    names = {"llm", "session", "settings", "wl"}
    leaked = []
    for r in main.app.routes:
        dep = getattr(r, "dependant", None)
        if dep is not None and any(q.name in names for q in dep.query_params):
            leaked.append(getattr(r, "path", ""))
    assert leaked == []
