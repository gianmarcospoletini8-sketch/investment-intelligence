"use client";

import Link from "next/link";
import { ErrorNote, useLoad } from "@/components/bits";
import type { HistoricalUniverse, WatchItem } from "@/lib/api";
import { api } from "@/lib/api";
import { dateTime, num } from "@/lib/format";

const MODEL_LABEL: Record<string, string> = { dcf_fcff: "Valutazione DCF", multiples: "Multipli" };

export default function Home() {
  const wl = useLoad(() => api.watchlist(), []);
  const ai = useLoad(() => api.aiStatus(), []);
  const runs = useLoad(() => api.calcRuns({ limit: 8 }), []);
  const hist = useLoad(() => api.historicalUniverse(), []);
  const all = wl.data ?? [];
  const kind = (w: WatchItem) => w.tipo ?? (w.valutabile ? "titolo" : "indice");
  const stocks = all.filter((w) => kind(w) === "titolo");
  const etfs = all.filter((w) => kind(w) === "etf");
  const indices = all.filter((w) => kind(w) === "indice");
  return (
    <>
      <h1>Titoli, ETF e indici seguiti</h1>
      <p className="muted">
        Elenco dalla watchlist (config/watchlist.json), diviso in tre sezioni. I titoli con l&apos;emittente indicato si
        possono valutare; ETF e indici servono per confronti e per i soldi non usati dai segnali.
      </p>
      <ErrorNote error={wl.error} />
      <div className="card">
        <h2>Titoli ({stocks.length})</h2>
        <table>
          <thead>
            <tr>
              <th>Titolo</th>
              <th>Settore</th>
              <th>Valuta</th>
              <th>Fonti dei prezzi</th>
              <th>Indice per il beta</th>
              <th>Valutazione</th>
            </tr>
          </thead>
          <tbody>
            {stocks.map((w) => (
              <tr key={w.id}>
                <td>
                  <Link href={`/titolo/${encodeURIComponent(w.id)}`}>
                    <strong>{w.id}</strong>
                  </Link>
                </td>
                <td className="small">{w.settore ?? <span className="muted">-</span>}</td>
                <td>{w.currency}</td>
                <td className="small">{w.sources.join(", ")}</td>
                <td>{w.benchmark ?? <span className="muted">-</span>}</td>
                <td className="small">
                  {w.valutabile ? "bilanci, DCF" + (w.peers.length ? ", multipli" : "") : <span className="muted">solo prezzi</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {wl.loading ? <p className="muted small">Caricamento...</p> : null}
      </div>
      <div className="card">
        <h2>ETF ({etfs.length})</h2>
        <p className="small muted">Candidati del modello per i soldi non usati: se ne scaricano i prezzi, non si valutano.</p>
        <OtherTable rows={etfs} index={false} />
      </div>
      <div className="card">
        <h2>Indici di riferimento ({indices.length})</h2>
        <p className="small muted">
          Seguiti tramite il loro ETF: indice per il beta dei titoli e termine di confronto delle simulazioni.
        </p>
        <OtherTable rows={indices} index />
      </div>
      <div className="card">
        <h2>Universo storico (solo per la taratura)</h2>
        <ErrorNote error={hist.error} />
        {hist.data ? <HistoricalSection data={hist.data} /> : null}
      </div>
      <div className="grid2">
        <div className="card">
          <h2>Analista AI</h2>
          <ErrorNote error={ai.error} />
          {ai.data ? (
            ai.data.configured ? (
              <p>
                Acceso, modello {ai.data.model}. Spesa di questo mese: <strong>{num(ai.data.spent_this_month_usd, 2)} $</strong> su un
                limite di {num(ai.data.monthly_budget_usd, 2)} $.
              </p>
            ) : (
              <p>Spento: manca la chiave dell&apos;API di Claude nel file .env (vedi docs/ANALISTA-AI.md).</p>
            )
          ) : null}
        </div>
        <div className="card">
          <h2>Ultimi calcoli</h2>
          <ErrorNote error={runs.error} />
          <ul className="plain small">
            {(runs.data ?? []).map((r) => (
              <li key={r.id}>
                <Link href={`/calcoli/${r.id}`}>
                  n. {r.id} · {MODEL_LABEL[r.model_name] ?? r.model_name} · {r.instrument}
                </Link>{" "}
                <span className="muted">{dateTime(r.started_at)}</span>
              </li>
            ))}
          </ul>
          {runs.data && !runs.data.length ? <p className="muted small">Nessun calcolo ancora.</p> : null}
        </div>
      </div>
    </>
  );
}

function OtherTable({ rows, index }: { rows: WatchItem[]; index: boolean }) {
  if (!rows.length) return <p className="muted small">Nessuno.</p>;
  return (
    <table>
      <thead>
        <tr>
          <th>{index ? "Indice (ETF)" : "ETF"}</th>
          <th>Cosa segue</th>
          <th>Area</th>
          <th>Valuta</th>
          <th>Fonti dei prezzi</th>
          <th>Usato per</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((w) => {
          const uses = [
            w.titoli_collegati ? `beta di ${w.titoli_collegati} titoli` : null,
            w.in_modello_etf ? "modello ETF" : null,
            index ? "confronti" : null,
          ].filter(Boolean);
          return (
            <tr key={w.id}>
              <td>
                <Link href={`/titolo/${encodeURIComponent(w.id)}`}>
                  <strong>{w.id}</strong>
                </Link>
              </td>
              <td className="small">{w.nome ?? <span className="muted">-</span>}</td>
              <td className="small">{w.paese ?? <span className="muted">-</span>}</td>
              <td>{w.currency}</td>
              <td className="small">{w.sources.join(", ")}</td>
              <td className="small">{uses.join(", ") || <span className="muted">-</span>}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

const STATUS_LABEL: Record<string, string> = {
  pronto: "pronto",
  watchlist: "gia' in watchlist",
  da_fare: "da fare",
  senza_prezzi: "senza prezzi",
  senza_cik: "emittente non trovato",
  senza_bilanci: "senza bilanci",
};

function HistoricalSection({ data }: { data: HistoricalUniverse }) {
  if (!data.pronto) {
    return (
      <p className="small muted">
        Non ancora scaricato. Si crea con <code>docker compose run --rm worker iip universo-storico</code>; poi nella
        Taratura si spunta &quot;Universo storico&quot;.
      </p>
    );
  }
  const counts: Record<string, number> = {};
  for (const t of data.titoli) counts[t.stato] = (counts[t.stato] ?? 0) + 1;
  const order = ["pronto", "watchlist", "da_fare", "senza_prezzi", "senza_cik", "senza_bilanci"];
  const categories = Array.from(new Set(data.etf.map((e) => e.categoria)));
  return (
    <>
      <p className="small muted">
        {data.titoli.length} titoli scelti a caso tra quelli nell&apos;S&amp;P 500 dal {data.dal} (anche quelli usciti o
        falliti, per non barare) e {data.etf.length} ETF. Non sono nella watchlist: non hanno scheda e non si valutano
        ogni notte, servono solo a rigiocare il passato. Elenco dei componenti aggiornato al{" "}
        {data.elenco_aggiornato_al ?? "-"}.
      </p>
      <p>
        {order
          .filter((k) => counts[k])
          .map((k) => `${STATUS_LABEL[k]}: ${counts[k]}`)
          .join(" · ")}
      </p>
      <details>
        <summary>Titoli ({data.titoli.length})</summary>
        <table>
          <thead>
            <tr>
              <th>Titolo</th>
              <th>Nome</th>
              <th>Stato</th>
              <th>Nell&apos;S&amp;P 500</th>
              <th>Fonti dei prezzi</th>
              <th>Note</th>
            </tr>
          </thead>
          <tbody>
            {[...data.titoli]
              .sort((a, b) => order.indexOf(a.stato) - order.indexOf(b.stato) || a.id.localeCompare(b.id))
              .map((t) => (
                <tr key={t.id}>
                  <td>
                    <strong>{t.id}</strong>
                    {t.quotato === false ? <span className="muted small"> (non piu' quotato)</span> : null}
                  </td>
                  <td className="small">{t.nome ?? <span className="muted">-</span>}</td>
                  <td className="small">{STATUS_LABEL[t.stato] ?? t.stato}</td>
                  <td className="small">
                    {t.periodi.map((p) => `${p.dal} - ${p.al ?? "oggi"}`).join("; ")}
                  </td>
                  <td className="small">{Object.keys(t.fonti).join(", ") || <span className="muted">-</span>}</td>
                  <td className="small">{t.nota ?? ""}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </details>
      <details>
        <summary>ETF ({data.etf.length})</summary>
        {categories.map((c) => (
          <div key={c}>
            <h3>{c}</h3>
            <p className="small">
              {data.etf
                .filter((e) => e.categoria === c)
                .map((e) => (
                  <span key={e.id} title={e.nome} className={e.prezzi ? undefined : "muted"}>
                    {e.id}
                    {e.prezzi ? "" : " (senza prezzi)"}{" "}
                  </span>
                ))}
            </p>
          </div>
        ))}
      </details>
    </>
  );
}
