"""Controllo di qualita' dei testi AI dal database (ADR 0059).

Commenti alle schede: se il modello configurato e' bocciato, o non e' ancora stato provato
mentre esiste un riferimento, i commenti in blocco restano col modello di riferimento finche'
una prova alla cieca non lo approva. Report e notizie: solo controllo e avviso, perche' non
hanno una prova alla cieca con cui raccogliere testi del modello nuovo.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from iip.ai import decision_ai, news_ai
from iip.ai import weekly_report as report_ai
from iip.config import Settings
from iip.db.repository import Repository
from iip.engines import ai_quality as q
from iip.engines.alerts.rules import Alert, ai_quality_alert

WINDOW_DAYS = 180
REPORT_MIN_TEXTS = 4  # un report a settimana: un mese di testi
FAILED = ("error", "refused")

TASKS = {
    "commenti": "Commenti alle schede",
    "report": "Report settimanale",
    "notizie": "Classificazione delle notizie",
}


def _comment_outcomes(
    repo: Repository, kinds: tuple[str, ...], since: datetime
) -> list[q.TextOutcome]:
    rows = repo.ai_comments_since(kinds, since)
    ratings = repo.latest_ratings([r.id for r in rows if r.kind == "prova"])
    out = []
    for r in rows:
        checked, removed, _ = decision_ai.removed_counts(r.validation or {})
        rating = ratings.get(r.id)
        out.append(
            q.TextOutcome(
                model=r.model,
                prompt_version=r.prompt_version,
                failed=r.status in FAILED,
                checked=checked,
                removed=removed,
                score=float(rating.score) if rating else None,
                production=r.kind != "prova",
            )
        )
    return out


def _news_outcomes(repo: Repository, since: datetime) -> list[q.TextOutcome]:
    return [
        q.TextOutcome(model=m, prompt_version=v, failed=st in FAILED)
        for m, v, st in repo.news_label_outcomes(since)
    ]


def _task(
    key: str, outcomes: list[q.TextOutcome], candidate: tuple[str, str], min_texts: int
) -> dict[str, Any]:
    stats = q.pair_stats(outcomes)
    cand = stats.get(candidate)
    ref = q.reference(stats, candidate)
    v = q.verdict(cand, ref, min_texts)
    return {
        "lavoro": key,
        "nome": TASKS[key],
        "modello": candidate[0],
        "versione": candidate[1],
        "esito": v.state,
        "motivi": v.reasons,
        "in_uso": cand.model_dump(mode="json") if cand else None,
        "riferimento": ref.model_dump(mode="json") if ref else None,
        "coppie": [s.model_dump(mode="json") for s in stats.values()],
    }


def quality_view(repo: Repository, settings: Settings, now: datetime) -> dict[str, Any]:
    """Esito del controllo per ogni lavoro e modello che useranno i commenti in blocco."""
    since = now - timedelta(days=WINDOW_DAYS)
    tasks = [
        _task(
            "commenti",
            _comment_outcomes(repo, ("commento", "prova"), since),
            (settings.ai_model_routine, decision_ai.PROMPT_VERSION),
            q.MIN_TEXTS,
        ),
        _task(
            "report",
            _comment_outcomes(repo, ("report",), since),
            (settings.ai_model_report, report_ai.PROMPT_VERSION),
            REPORT_MIN_TEXTS,
        ),
        _task(
            "notizie",
            _news_outcomes(repo, since),
            (settings.ai_model_news, news_ai.PROMPT_VERSION),
            q.MIN_TEXTS,
        ),
    ]
    model, note = _gate(tasks[0], settings.ai_model_routine)
    return {
        "lavori": tasks,
        "commenti_modello": model,
        "commenti_nota": note,
        "soglie": {
            "testi_minimi": q.MIN_TEXTS,
            "falliti_massimo": q.MAX_FAILED,
            "frasi_tolte_massimo": q.MAX_REMOVED,
            "peggioramento_frasi_tolte": q.MAX_REMOVED_WORSE,
            "calo_voto_massimo": q.MAX_SCORE_DROP,
        },
        "versione_modello": q.MODEL_VERSION,
    }


def _gate(task: dict[str, Any], configured: str) -> tuple[str, str]:
    ref = task["riferimento"]
    if task["esito"] in ("approvato", "primo") or ref is None or ref["model"] == configured:
        return configured, ""
    why = "bocciato" if task["esito"] == "bocciato" else "non ancora provato"
    return ref["model"], (
        f"{configured} {why} nel controllo di qualita': i commenti restano con {ref['model']} "
        "finche' una prova alla cieca non lo approva"
    )


def comment_model(repo: Repository, settings: Settings, now: datetime) -> tuple[str, str]:
    """Modello per i commenti in blocco dopo il controllo di qualita' (modello, nota)."""
    since = now - timedelta(days=WINDOW_DAYS)
    task = _task(
        "commenti",
        _comment_outcomes(repo, ("commento", "prova"), since),
        (settings.ai_model_routine, decision_ai.PROMPT_VERSION),
        q.MIN_TEXTS,
    )
    return _gate(task, settings.ai_model_routine)


def quality_alerts(repo: Repository, settings: Settings, now: datetime) -> list[Alert]:
    """Un avviso per ogni lavoro bocciato (una volta per modello e versione)."""
    view = quality_view(repo, settings, now)
    return [
        ai_quality_alert(t["nome"], t["modello"], t["versione"], t["motivi"])
        for t in view["lavori"]
        if t["esito"] == "bocciato"
    ]
