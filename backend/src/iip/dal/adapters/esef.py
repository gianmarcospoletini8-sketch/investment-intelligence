"""Bilanci annuali europei in formato ESEF, dal repository filings.xbrl.org (XBRL International).

- Indice dei depositi: API JSON:API su https://filings.xbrl.org/api/filings
  (filtri es. ``filter[country]=IT``, ``include=entity``, paginazione ``page[size]``).
- Ogni deposito offre una versione xBRL-JSON (specifica OIM di XBRL International), che
  qui viene letta: ``facts`` -> {id: {value, decimals, dimensions: {concept, entity,
  period, unit, ...}}}.

Limiti dichiarati dalla fonte: il repository non e' completo, la data del report e'
dedotta dai fatti, la data di aggiunta puo' essere successiva al deposito.

Scelte prudenti:
- solo fatti numerici senza dimensioni aggiuntive (cioe' i totali consolidati);
- ``known_at`` = data di pubblicazione se l'indice la fornisce, altrimenti la data di
  aggiunta all'indice, che e' successiva o uguale al deposito reale: e' prudente ma
  stimata, quindi ``known_at_is_estimated = True``.

DA VERIFICARE al primo avvio reale: i nomi esatti degli attributi dell'indice (letti
in modo difensivo, vedi ``_filing_dates``).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from iip.core.periods import Period, classify_duration
from iip.core.provenance import License, Nature, Provenance, SourceTier
from iip.core.units import ISO_4217, Unit, UnitKind
from iip.dal.adapters.common import Clock, utcnow
from iip.dal.contracts import Domain, ProviderError, ProviderInfo
from iip.dal.http import SourceClient
from iip.dal.models import Fact, FetchResult, Quarantined

INFO = ProviderInfo(
    source_id="xbrl_filings",
    name="filings.xbrl.org (ESEF, XBRL International)",
    tier=SourceTier.OFFICIAL,
    license=License.INTERNAL,
    domains=frozenset({Domain.FUNDAMENTALS_EU}),
    max_requests_per_second=1.0,
    homepage="https://filings.xbrl.org",
    notes="Repository non completo; solo relazioni annuali ESEF.",
)

BASE = "https://filings.xbrl.org"
CORE_DIMENSIONS = {"concept", "entity", "period", "unit", "language"}


def parse_oim_unit(raw: str | None) -> Unit | None:
    """'iso4217:EUR', 'iso4217:EUR/xbrli:shares', 'xbrli:shares', 'xbrli:pure'."""
    if raw is None:
        return None
    parts = [p.split(":", 1)[-1] for p in raw.split("/")]
    if len(parts) == 1:
        p = parts[0]
        if p in ISO_4217 and raw.startswith("iso4217:"):
            return Unit(kind=UnitKind.MONEY, currency=p, label=raw)
        if p == "shares":
            return Unit(kind=UnitKind.SHARES, label=raw)
        if p == "pure":
            return Unit(kind=UnitKind.RATIO, label=raw)
    if len(parts) == 2 and parts[1] == "shares" and parts[0] in ISO_4217:
        return Unit(kind=UnitKind.MONEY_PER_SHARE, currency=parts[0], label=raw)
    return Unit(kind=UnitKind.OTHER, label=raw)


def _oim_date(text: str) -> date:
    """Le date OIM sono istanti: '2024-01-01T00:00:00' come fine periodo indica la fine
    del 31/12/2023 (estremo escluso). Riportiamo all'ultimo giorno incluso."""
    if "T" not in text:
        return date.fromisoformat(text)
    dt = datetime.fromisoformat(text)
    if dt.time() == datetime.min.time():
        return (dt - timedelta(days=1)).date()
    return dt.date()


def parse_oim_period(raw: str) -> Period:
    if "/" in raw:
        a, b = raw.split("/", 1)
        start = date.fromisoformat(a[:10])  # l'inizio e' incluso
        end = _oim_date(b)
        return Period(type=classify_duration(start, end), start=start, end=end)
    end = _oim_date(raw)
    return Period(type=classify_duration(None, end), end=end)


def lei_from_entity(raw: str, namespaces: dict[str, str] | None = None) -> str:
    """Identificativo dell'entita' -> 'LEI:...'. Nel formato xBRL-JSON (OIM) e' un QName con
    prefisso dichiarato in ``documentInfo.namespaces`` ('lei:5299...' con
    lei = 'http://standards.iso.org/iso/17442'); si accetta anche lo schema esteso
    ('http://standards.iso.org/iso/17442:5299...')."""
    scheme, _, ident = raw.rpartition(":")
    scheme = (namespaces or {}).get(scheme, scheme)
    if "17442" not in scheme or len(ident) != 20:
        raise ValueError(f"identificativo entita' non LEI: {raw!r}")
    return f"LEI:{ident.upper()}"


def parse_xbrl_json(
    doc: dict[str, Any],
    known_at: datetime,
    known_at_is_estimated: bool,
    source_ref: str,
    clock: Clock = utcnow,
) -> FetchResult:
    retrieved_at = clock()
    result = FetchResult()
    seen: set[tuple[object, ...]] = set()
    namespaces = (doc.get("documentInfo") or {}).get("namespaces") or {}
    for fid, fact in (doc.get("facts") or {}).items():
        dims = fact.get("dimensions") or {}
        if set(dims) - CORE_DIMENSIONS:
            continue  # fatto con dimensioni (segmenti, componenti del patrimonio...)
        unit = parse_oim_unit(dims.get("unit"))
        if unit is None:
            continue  # fatto non numerico (testo, date)
        try:
            subject = lei_from_entity(dims["entity"], namespaces)
            period = parse_oim_period(dims["period"])
            value = Decimal(str(fact["value"]))
            if not value.is_finite():
                raise ValueError("valore non finito")
            key = (subject, dims["concept"], period, unit.label, value)
            if key in seen:
                continue  # lo stesso fatto ripetuto in piu' punti del documento
            seen.add(key)
            result.facts.append(
                Fact(
                    subject=subject,
                    metric=dims["concept"],
                    value=value,
                    unit=unit,
                    period=period,
                    provenance=Provenance(
                        source_id=INFO.source_id,
                        source_ref=source_ref,
                        nature=Nature.OFFICIAL,
                        known_at=known_at,
                        known_at_is_estimated=known_at_is_estimated,
                        retrieved_at=retrieved_at,
                    ),
                )
            )
        except (KeyError, ValueError, InvalidOperation) as exc:
            result.quarantined.append(
                Quarantined(
                    source_id=INFO.source_id,
                    entity=str(dims.get("entity")),
                    reason=f"fatto {fid} non valido: {exc}",
                    payload=fact,
                    detected_at=retrieved_at,
                )
            )
    # Coerenza interna: lo stesso concetto e periodo con valori diversi e' un'anomalia.
    by_key: dict[tuple[object, ...], set[Decimal]] = {}
    for f in result.facts:
        by_key.setdefault((f.subject, f.metric, f.period, f.unit.label), set()).add(f.value)
    clashes = {k for k, v in by_key.items() if len(v) > 1}
    if clashes:
        kept = []
        for f in result.facts:
            if (f.subject, f.metric, f.period, f.unit.label) in clashes:
                result.quarantined.append(
                    Quarantined(
                        source_id=INFO.source_id,
                        entity=f.subject,
                        reason=f"valori discordanti per {f.metric} nello stesso documento",
                        payload=f.model_dump(mode="json"),
                        detected_at=retrieved_at,
                    )
                )
            else:
                kept.append(f)
        result.facts = kept
    return result


def _parse_dt(v: Any) -> datetime | None:
    if not v:
        return None
    dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _filing_dates(attrs: dict[str, Any]) -> tuple[datetime, bool]:
    """Restituisce (known_at, stimato). Attributi letti in modo difensivo."""
    published = _parse_dt(attrs.get("published"))
    if published is not None:
        return published, False
    for name in ("date_added", "added", "processed"):
        dt = _parse_dt(attrs.get(name))
        if dt is not None:
            return dt, True
    raise ProviderError("xbrl_filings: nessuna data utilizzabile nel deposito")


class EsefAdapter:
    def __init__(self, client: SourceClient | None = None, clock: Clock = utcnow):
        self._client = client or SourceClient(INFO.source_id, INFO.max_requests_per_second)
        self._clock = clock

    @property
    def info(self) -> ProviderInfo:
        return INFO

    def list_filings(self, lei: str) -> list[dict[str, Any]]:
        # Filtro documentato dall'API (attributi delle risorse collegate con il punto).
        flt = json.dumps([{"name": "entity.identifier", "op": "eq", "val": lei}])
        resp = self._client.get(f"{BASE}/api/filings", params={"filter": flt, "page[size]": "100"})
        try:
            data = resp.json().get("data", [])
        except ValueError as exc:
            raise ProviderError(f"xbrl_filings: risposta non JSON ({exc})") from exc
        return list(data)

    def company_facts(self, entity_id: str) -> FetchResult:
        """Tutti i fatti di tutti i depositi ESEF disponibili per il LEI indicato."""
        lei = entity_id.upper().removeprefix("LEI:")
        result = FetchResult()
        for filing in self.list_filings(lei):
            attrs = filing.get("attributes", {})
            json_url = attrs.get("json_url")
            if not json_url:
                result.missing += 1  # deposito senza versione xBRL-JSON (errore tecnico)
                continue
            known_at, estimated = _filing_dates(attrs)
            doc = self._client.get(BASE + json_url if json_url.startswith("/") else json_url)
            try:
                payload = doc.json()
            except ValueError as exc:
                raise ProviderError(f"xbrl_filings: xBRL-JSON non valido ({exc})") from exc
            ref = str(attrs.get("fxo_id") or filing.get("id"))
            result.extend(parse_xbrl_json(payload, known_at, estimated, ref, self._clock))
        return result
