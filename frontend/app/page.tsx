"use client";

import Link from "next/link";
import { ErrorNote, useLoad } from "@/components/bits";
import type { WatchItem } from "@/lib/api";
import { api } from "@/lib/api";
import { dateTime, num } from "@/lib/format";

const MODEL_LABEL: Record<string, string> = { dcf_fcff: "Valutazione DCF", multiples: "Multipli" };

export default function Home() {
  const wl = useLoad(() => api.watchlist(), []);
  const ai = useLoad(() => api.aiStatus(), []);
  const runs = useLoad(() => api.calcRuns({ limit: 8 }), []);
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
