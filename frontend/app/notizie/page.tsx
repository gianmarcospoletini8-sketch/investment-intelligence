"use client";

// Notizie di tutta la watchlist (ADR 0052): risultati in arrivo, ultimo movimento e notizie
// rilevanti degli ultimi giorni, titolo per titolo.
import Link from "next/link";
import { useState } from "react";
import { BriefList, EarningsNote, ToneBadge } from "@/components/NewsView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

export default function Notizie() {
  const [days, setDays] = useState(7);
  const feed = useLoad(() => api.newsFeed(days), [days]);
  const soon = (feed.data?.titoli ?? []).filter((t) => t.prossimi_risultati && t.prossimi_risultati.giorni <= 14);
  return (
    <>
      <h1>Notizie della watchlist</h1>
      <div className="actions" style={{ marginBottom: 12 }}>
        <label className="small">
          Ultimi{" "}
          <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {[3, 7, 14, 30].map((d) => (
              <option key={d} value={d}>
                {d} giorni
              </option>
            ))}
          </select>
        </label>
      </div>
      <ErrorNote error={feed.error} />
      {feed.loading ? <p className="muted small">Caricamento...</p> : null}

      {soon.length ? (
        <section className="card">
          <h2>Risultati nelle prossime due settimane</h2>
          {soon.map((t) => (
            <EarningsNote key={t.instrument} id={t.instrument} e={t.prossimi_risultati} />
          ))}
        </section>
      ) : null}

      <section className="card">
        <h2>Titolo per titolo</h2>
        <table>
          <thead>
            <tr>
              <th>Titolo</th>
              <th>Ultima seduta oltre l&apos;indice</th>
              <th>Tono</th>
              <th>Notizie rilevanti</th>
            </tr>
          </thead>
          <tbody>
            {(feed.data?.titoli ?? []).map((t) => {
              const m = t.ultimo_movimento;
              return (
                <tr key={t.instrument}>
                  <td>
                    <Link href={`/titolo/${encodeURIComponent(t.instrument)}#notizie`}>{t.instrument}</Link>
                    <div className="small muted">{t.storie_totali} storie</div>
                  </td>
                  <td>
                    {m ? (
                      <>
                        <span style={{ fontWeight: m.anomalo ? 700 : 400 }}>{pct(m.movimento_anomalo)}</span>
                        <div className="small muted">
                          {new Date(m.seduta + "T12:00:00").toLocaleDateString("it-IT")} ·{" "}
                          {num(Math.abs(m.volte_deviazione_tipica), 1)} volte il solito
                        </div>
                      </>
                    ) : (
                      <span className="muted small">n.d.</span>
                    )}
                  </td>
                  <td className="small">
                    {t.tono.positive ? <ToneBadge tone="positivo" relevance={String(t.tono.positive)} /> : null}{" "}
                    {t.tono.negative ? <ToneBadge tone="negativo" relevance={String(t.tono.negative)} /> : null}
                    {!t.tono.positive && !t.tono.negative ? <span className="muted">-</span> : null}
                  </td>
                  <td>
                    <BriefList items={t.notizie} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {feed.data ? <p className="small muted">{feed.data.nota}</p> : null}
      </section>
    </>
  );
}
