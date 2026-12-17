import io
import zipfile
from datetime import UTC, date, datetime
from decimal import Decimal

from iip.dal.adapters.sec_insider import parse_day, parse_zip
from iip.engines.insider import clusters, summarize


def t(day: date, code: str, owner: str, shares: float = 100, price: float = 10,
      acquired: bool | None = None) -> dict:  # fmt: skip
    return {
        "trans_date": day, "code": code, "owner_name": owner, "shares": Decimal(str(shares)),
        "price": Decimal(str(price)),
        "acquired": code in ("P", "A", "M") if acquired is None else acquired,
    }  # fmt: skip


def test_summary_buys_sells_others() -> None:
    today = date(2026, 12, 1)
    trades = [
        t(date(2026, 6, 1), "P", "A"), t(date(2026, 6, 10), "P", "B"),
        t(date(2026, 6, 20), "P", "C"),
        t(date(2026, 7, 1), "S", "D", 50, 20), t(date(2026, 7, 2), "F", "D"),
        t(date(2026, 8, 1), "A", "E", 1000, 0), t(date(2024, 1, 1), "P", "Z"),
    ]  # fmt: skip
    s = summarize(trades, today)
    assert s["acquisti"]["operazioni"] == 3 and s["acquisti"]["controvalore"] == 3000
    assert s["vendite"]["controvalore"] == 1000 and s["saldo_controvalore"] == 2000
    assert s["altre_operazioni"] == {"assegnazioni": 1, "azioni trattenute per le tasse": 1}
    assert len(s["grappoli"]) == 1 and "grappolo" in s["verdetto"]


def test_no_cluster_and_empty() -> None:
    assert clusters([t(date(2026, 1, 1), "P", "A"), t(date(2026, 3, 1), "P", "B")]) == []
    assert "nessun" in summarize([], date(2026, 1, 1))["verdetto"]


def _zip() -> bytes:
    sub = ("ACCESSION_NUMBER\tFILING_DATE\tPERIOD_OF_REPORT\tDOCUMENT_TYPE\tISSUERCIK\tISSUERNAME\t"
           "ISSUERTRADINGSYMBOL\n"
           "0001-1\t05-MAR-2026\t03-MAR-2026\t4\t320193\tApple Inc.\taapl\n"
           "0002-1\t05-MAR-2026\t03-MAR-2026\t4\t789019\tMicrosoft\tMSFT\n")  # fmt: skip
    own = ("ACCESSION_NUMBER\tRPTOWNERCIK\tRPTOWNERNAME\tRPTOWNER_RELATIONSHIP\tRPTOWNER_TITLE\n"
           "0001-1\t1214156\tCook Timothy\tOFFICER\tCEO\n")  # fmt: skip
    tr = ("ACCESSION_NUMBER\tNONDERIV_TRANS_SK\tSECURITY_TITLE\tTRANS_DATE\tTRANS_CODE\t"
          "TRANS_SHARES\tTRANS_PRICEPERSHARE\tTRANS_ACQUIRED_DISP_CD\tSHRS_OWND_FOLWNG_TRANS\t"
          "DIRECT_INDIRECT_OWNERSHIP\n"
          "0001-1\t11\tCommon Stock\t03-MAR-2026\tS\t1000\t230.5\tD\t3000000\tD\n"
          "0002-1\t12\tCommon Stock\t03-MAR-2026\tP\t10\t400\tA\t10\tI\n")  # fmt: skip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("SUBMISSION.tsv", sub)
        z.writestr("REPORTINGOWNER.tsv", own)
        z.writestr("NONDERIV_TRANS.tsv", tr)
    return buf.getvalue()


def test_parse_zip_filters_issuers() -> None:
    at = datetime(2026, 12, 1, tzinfo=UTC)
    rows = parse_zip(_zip(), {"CIK0000320193"}, at)
    assert len(rows) == 1
    r = rows[0]
    assert r.ticker == "AAPL" and r.code == "S" and not r.acquired and r.direct
    assert r.shares == Decimal("1000") and r.price == Decimal("230.5")
    assert r.owner_name == "Cook Timothy" and r.relationship == "OFFICER"
    assert r.filing_date == date(2026, 3, 5) and r.known_at.date() == date(2026, 3, 6)
    assert parse_day("03-mar-2026") == date(2026, 3, 3)
