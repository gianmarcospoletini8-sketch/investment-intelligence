"use client";

import Link from "next/link";
import { ErrorNote, useLoad } from "@/components/bits";
import { useTr } from "@/components/LangProvider";
import { api } from "@/lib/api";
import { dateTime, pct } from "@/lib/format";

function sp(x: number | null | undefined): string {
  return x == null ? "-" : `${x > 0 ? "+" : ""}${pct(x)}`;
}

function link(id: string) {
  return <Link href={`/titolo/${encodeURIComponent(id)}`}>{id}</Link>;
}

/** In 30 secondi cosa è cambiato da ieri: prezzi, schede, avvisi, notizie (ADR 0094). */
export default function TodayPage() {
  const d = useLoad(() => api.today(), []);
  const t = d.data;
  const tr = useTr();
  return (
    <>
      <h1>{tr("Oggi", "Today")}</h1>
      <ErrorNote error={d.error} />
      {t && (
        <>
          <p className="muted small">
            {tr("Aggiornato al", "Updated")} {dateTime(t.as_of)}.
          </p>
          {t.niente_di_nuovo && (
            <p>
              {tr(
                "Niente di importante da ieri: nessun giudizio cambiato, nessun avviso, nessuna notizia rilevante.",
                "Nothing important since yesterday: no verdict changed, no alert, no relevant news.",
              )}
            </p>
          )}
          <div className="card">
            <h2>{tr("Mercato e posizioni", "Market and positions")}</h2>
            <p>
              {t.mercato.map((m, i) => (
                <span key={m.indice}>
                  {i > 0 ? " · " : ""}
                  {m.indice} <strong>{sp(m.movimento)}</strong>
                </span>
              ))}
            </p>
            {t.posizioni.length > 0 && (
              <p className="small">
                {tr("Posizioni simulate", "Paper positions")}:{" "}
                {t.posizioni.map((p, i) => (
                  <span key={p.titolo}>
                    {i > 0 ? ", " : ""}
                    {link(p.titolo)} {sp(p.movimento)}
                  </span>
                ))}
              </p>
            )}
            {t.movimenti_maggiori.length > 0 && (
              <p className="small">
                {tr("Movimenti maggiori", "Largest moves")}:{" "}
                {t.movimenti_maggiori.map((m, i) => (
                  <span key={m.titolo}>
                    {i > 0 ? ", " : ""}
                    {link(m.titolo)} {sp(m.movimento)}
                  </span>
                ))}
              </p>
            )}
            {t.movimenti_anomali.length > 0 && (
              <p className="small">
                {tr("Movimenti insoliti", "Unusual moves")}:{" "}
                {t.movimenti_anomali.map((m, i) => (
                  <span key={m.titolo}>
                    {i > 0 ? ", " : ""}
                    {link(m.titolo)} {sp(m.rendimento_titolo)} (
                    {m.volte_deviazione_tipica.toFixed(1)}{" "}
                    {tr("volte il normale", "times normal")})
                  </span>
                ))}
              </p>
            )}
          </div>
          {(t.giudizi_cambiati.length > 0 || t.nuove_schede.length > 0) && (
            <div className="card">
              <h2>{tr("Schede", "Decision cards")}</h2>
              <ul className="small">
                {t.giudizi_cambiati.map((c) => (
                  <li key={c.titolo}>
                    {link(c.titolo)}: {tr("da", "from")} &quot;{c.prima}&quot;{" "}
                    {tr("a", "to")} &quot;{c.ora}
                    &quot;
                    {c.in_portafoglio ? tr(" (in portafoglio)", " (held)") : ""}
                  </li>
                ))}
                {t.nuove_schede.length > 0 && (
                  <li>
                    {tr("Nuove schede", "New cards")}:{" "}
                    {t.nuove_schede.join(", ")}
                  </li>
                )}
              </ul>
            </div>
          )}
          {t.avvisi_totali > 0 && (
            <div className="card">
              <h2>
                {tr(
                  "Avvisi delle ultime 24 ore",
                  "Alerts in the last 24 hours",
                )}{" "}
                ({t.avvisi_totali})
              </h2>
              <ul className="small">
                {t.avvisi.map((a, i) => (
                  <li key={i}>{a.testo}</li>
                ))}
              </ul>
            </div>
          )}
          {t.notizie.length > 0 && (
            <div className="card">
              <h2>{tr("Notizie rilevanti", "Relevant news")}</h2>
              <ul className="small">
                {t.notizie.flatMap((n) =>
                  n.notizie.map((s, i) => (
                    <li key={`${n.titolo}-${i}`}>
                      {link(n.titolo)}:{" "}
                      <a href={s.url} target="_blank" rel="noreferrer">
                        {s.titolo}
                      </a>{" "}
                      <span className="muted">({s.testata})</span>
                    </li>
                  )),
                )}
              </ul>
            </div>
          )}
          {t.risultati_in_arrivo.length > 0 && (
            <div className="card">
              <h2>
                {tr(
                  "Risultati trimestrali nei prossimi 7 giorni",
                  "Quarterly results in the next 7 days",
                )}
              </h2>
              <ul className="small">
                {t.risultati_in_arrivo.map((r) => (
                  <li key={r.titolo}>
                    {link(r.titolo)}: {r.data} (
                    {r.giorni === 0
                      ? tr("oggi", "today")
                      : tr(`tra ${r.giorni} giorni`, `in ${r.giorni} days`)}
                    , {r.ora_testo})
                    {r.stima ? tr(", data stimata", ", estimated date") : ""}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="muted small">{t.nota}</p>
        </>
      )}
    </>
  );
}
