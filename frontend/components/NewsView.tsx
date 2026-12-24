"use client";

// Notizie del titolo (ADR 0052): prossimi risultati, prezzo con le notizie e i movimenti
// anomali, quanto pesano i comunicati e le notizie, elenco delle storie.
import type { Data } from "plotly.js";
import { useState } from "react";
import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api, type NewsAi, type NewsBrief, type NextEarnings, type Prices } from "@/lib/api";
import { num, pct } from "@/lib/format";

const TONE_COLOR: Record<string, string> = {
  positivo: "#1a7f37",
  negativo: "#c62828",
  neutro: "#8a8a85",
  misto: "#b26b00",
};

export function ToneBadge({ tone, relevance }: { tone?: string | null; relevance?: string | null }) {
  if (!tone) return null;
  return (
    <span
      className="badge"
      style={{ color: TONE_COLOR[tone] ?? "#666", background: "#f4f4f2" }}
      title="Giudizio dell'AI (Haiku) sul fatto, non sulla reazione della borsa"
    >
      {tone}
      {relevance ? ` · ${relevance}` : ""}
    </span>
  );
}

export function EarningsNote({ e, id }: { e: NextEarnings | null; id?: string }) {
  if (!e) return null;
  const when = new Date(e.data + "T12:00:00").toLocaleDateString("it-IT", { dateStyle: "long" });
  const soon = e.giorni <= 7;
  return (
    <div className={soon ? "notice" : "small"} style={soon ? undefined : { marginBottom: 8 }}>
      <strong>
        {id ? `${id}: ` : ""}Prossimi risultati {e.stima ? "stimati per il" : "il"} {when}
      </strong>
      {!e.stima && e.ora ? ` (${e.ora_testo})` : ""}
      {e.trimestre ? `, trimestre ${e.trimestre}` : ""} · tra {e.giorni} giorni.{" "}
      {soon ? "Nel giorno dei risultati il prezzo si muove molto piu' del solito: meglio non comprare tutto alla vigilia. " : ""}
      <span className="muted small">{e.nota}</span>
    </div>
  );
}

function aiLine(ai: NewsAi | null) {
  if (!ai) return null;
  return (
    <>
      {" "}
      <ToneBadge tone={ai.tono} relevance={ai.rilevanza} />
      {ai.riguarda && ai.riguarda !== "si" ? (
        <span className="muted small"> ({ai.riguarda === "no" ? "non riguarda la societa'" : "la cita tra altre"})</span>
      ) : null}
    </>
  );
}

export function BriefList({ items }: { items: NewsBrief[] }) {
  if (!items.length) return <span className="muted small">nessuna notizia trovata nelle fonti</span>;
  return (
    <ul className="plain small">
      {items.map((n, i) => (
        <li key={i}>
          {n.tipo === "ufficiale" ? <strong>[comunicato] </strong> : null}
          {n.url ? (
            <a href={n.url} target="_blank" rel="noreferrer">
              {n.titolo}
            </a>
          ) : (
            n.titolo
          )}{" "}
          <span className="muted">
            {n.testata ? `${n.testata} · ` : ""}
            {n.argomento}
          </span>
          <ToneBadge tone={n.tono} relevance={n.rilevanza} />
        </li>
      ))}
    </ul>
  );
}

function NewsChart({ p, marks }: { p: Prices; marks: { date: string; label: string; color: string; symbol: string }[] }) {
  const idx = new Map(p.dates.map((d, i) => [d, i]));
  const pts = marks.filter((m) => idx.has(m.date));
  return (
    <TimeChart
      data={[
        {
          type: "scatter",
          mode: "lines",
          x: p.dates,
          y: p.close,
          line: { color: SERIES_1, width: 1.5 },
          hovertemplate: `%{x|%d/%m/%Y}: %{y:,.2f} ${p.currency ?? ""}<extra></extra>`,
          name: "Chiusura",
        } as Data,
        {
          type: "scatter",
          mode: "markers",
          x: pts.map((m) => m.date),
          y: pts.map((m) => p.close[idx.get(m.date)!]),
          marker: { color: pts.map((m) => m.color), symbol: pts.map((m) => m.symbol), size: 10, line: { width: 1, color: "#fff" } },
          text: pts.map((m) => m.label),
          hovertemplate: "%{x|%d/%m/%Y}<br>%{text}<extra></extra>",
          name: "Notizie",
        } as Data,
      ]}
      layout={{
        height: 300,
        hovermode: "closest",
        xaxis: { ...AXIS, type: "date" },
        yaxis: { ...AXIS, title: { text: p.currency ?? "" } },
        showlegend: false,
      }}
    />
  );
}

export default function NewsView({ id, asOf }: { id: string; asOf?: string }) {
  const days = 90;
  const view = useLoad(() => api.news(id, days, asOf), [id, asOf]);
  const mv = useLoad(() => api.newsMoves(id, days, asOf), [id, asOf]);
  const prices = useLoad(() => api.prices(id, days + 10, asOf), [id, asOf]);
  const [showImpact, setShowImpact] = useState(false);
  const impact = useLoad(
    () => (showImpact ? api.newsImpact(id, asOf) : Promise.resolve(null)),
    [id, asOf, showImpact],
  );
  const [all, setAll] = useState(false);

  // Segni sul grafico: comunicati ufficiali (rombi), notizie rilevanti per tono (cerchi),
  // movimenti anomali senza notizie rilevanti (croci).
  const marks: { date: string; label: string; color: string; symbol: string }[] = [];
  const bySession = new Map<string, string[]>();
  for (const s of view.data?.storie ?? []) {
    if (!s.seduta_reazione) continue;
    const relevant = s.tipo === "ufficiale" || (s.ai && s.ai.riguarda === "si" && s.ai.rilevanza !== "bassa");
    if (!relevant) continue;
    const list = bySession.get(s.seduta_reazione) ?? [];
    list.push(`${s.tipo === "ufficiale" ? "[comunicato] " : ""}${s.titolo.slice(0, 90)}`);
    bySession.set(s.seduta_reazione, list);
    marks.push({
      date: s.seduta_reazione,
      label: list.join("<br>"),
      color: s.tipo === "ufficiale" ? "#5b3fc4" : TONE_COLOR[s.ai?.tono ?? "neutro"],
      symbol: s.tipo === "ufficiale" ? "diamond" : "circle",
    });
  }
  for (const m of mv.data?.movimenti_forti ?? []) {
    if (bySession.has(m.seduta)) continue;
    marks.push({
      date: m.seduta,
      label: `Movimento anomalo ${pct(m.movimento_anomalo)} senza notizie rilevanti`,
      color: "#191919",
      symbol: "x",
    });
  }
  const tone = view.data?.riepilogo.tono_ultimi_giorni;
  const stories = (view.data?.storie ?? []).filter(
    (s) => all || s.tipo === "ufficiale" || !s.ai || (s.ai.riguarda !== "no" && s.ai.rilevanza !== "bassa"),
  );

  return (
    <>
      <ErrorNote error={view.error ?? mv.error} />
      <EarningsNote e={mv.data?.prossimi_risultati ?? null} />
      {view.data && tone ? (
        <div className="tiles" style={{ marginBottom: 12 }}>
          <Tile k={`Storie negli ultimi ${days} giorni`} v={num(view.data.riepilogo.storie, 0)} sub={`${view.data.riepilogo.ufficiali} comunicati ufficiali`} />
          <Tile k="Lette dall'AI" v={num(view.data.riepilogo.classificate_ai, 0)} sub="solo le notizie nuove, mai l'archivio" />
          <Tile
            k={`Tono, ultimi ${tone.giorni} giorni`}
            v={
              <>
                <span style={{ color: TONE_COLOR.positivo }}>{tone.positive}+</span>{" "}
                <span style={{ color: TONE_COLOR.negativo }}>{tone.negative}-</span>
              </>
            }
            sub={`${tone.neutre} neutre, ${tone.miste} miste`}
          />
          <Tile k="Movimenti forti" v={num(mv.data?.movimenti_forti.length ?? 0, 0)} sub={`oltre 2,5 volte il solito rispetto a ${mv.data?.indice ?? "l'indice"}`} />
        </div>
      ) : null}
      {prices.data && prices.data.dates.length ? <NewsChart p={prices.data} marks={marks} /> : null}
      <p className="small muted">
        Rombi viola: comunicati ufficiali. Cerchi: notizie rilevanti per l&apos;AI (verde positiva, rosso negativa, grigio
        neutra). Croci: movimenti anomali senza notizie rilevanti nelle fonti.
      </p>

      {mv.data?.movimenti_forti.length ? (
        <>
          <h3>Sedute con movimenti forti e notizie del giorno</h3>
          <table>
            <thead>
              <tr>
                <th>Seduta</th>
                <th>Oltre l&apos;indice</th>
                <th>Volte il solito</th>
                <th>Notizie</th>
              </tr>
            </thead>
            <tbody>
              {mv.data.movimenti_forti.map((m) => (
                <tr key={m.seduta}>
                  <td>{new Date(m.seduta + "T12:00:00").toLocaleDateString("it-IT")}</td>
                  <td style={{ color: m.movimento_anomalo >= 0 ? TONE_COLOR.positivo : TONE_COLOR.negativo }}>
                    {pct(m.movimento_anomalo)}
                  </td>
                  <td>{num(Math.abs(m.volte_deviazione_tipica), 1)}</td>
                  <td>
                    <BriefList items={m.notizie} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small muted">{mv.data.nota}</p>
        </>
      ) : null}

      <h3>Quanto pesano sul prezzo</h3>
      {!showImpact ? (
        <button className="secondary" onClick={() => setShowImpact(true)}>
          Calcola su 10 anni
        </button>
      ) : (
        <>
          <ErrorNote error={impact.error} />
          {impact.loading ? <p className="muted small">Calcolo in corso...</p> : null}
          {impact.data ? (
            <>
              <ul className="plain small">
                {impact.data.lettura.map((l, i) => (
                  <li key={i}>{l}</li>
                ))}
              </ul>
              <p className="small muted">
                {impact.data.metodo} {impact.data.avvertenza}
              </p>
            </>
          ) : null}
        </>
      )}

      <h3>Notizie</h3>
      <label className="small">
        <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Mostra anche quelle poco
        rilevanti o che non riguardano la societa&apos;
      </label>
      <table>
        <thead>
          <tr>
            <th>Pubblicata</th>
            <th>Notizia</th>
            <th>Argomento</th>
            <th>Seduta di reazione</th>
          </tr>
        </thead>
        <tbody>
          {stories.slice(0, 80).map((s, i) => (
            <tr key={i}>
              <td className="small">{new Date(s.pubblicata).toLocaleString("it-IT", { dateStyle: "short", timeStyle: "short" })}</td>
              <td>
                {s.tipo === "ufficiale" ? <strong>[comunicato] </strong> : null}
                {s.url ? (
                  <a href={s.url} target="_blank" rel="noreferrer">
                    {s.titolo}
                  </a>
                ) : (
                  s.titolo
                )}
                <span className="muted small">
                  {" "}
                  {s.testata}
                  {s.altre_versioni.length ? ` + ${s.altre_versioni.length} altre fonti` : ""}
                </span>
                {aiLine(s.ai)}
              </td>
              <td className="small">{s.argomento_nome}</td>
              <td className="small">
                {s.seduta_reazione ? new Date(s.seduta_reazione + "T12:00:00").toLocaleDateString("it-IT") : "in attesa"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {view.data ? (
        <ul className="plain small muted">
          {view.data.limiti.map((l, i) => (
            <li key={i}>{l}</li>
          ))}
          <li>{view.data.avvertenza}</li>
        </ul>
      ) : null}
    </>
  );
}
