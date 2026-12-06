"use client";

import Link from "next/link";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { dateTime, num } from "@/lib/format";

const MODEL_LABEL: Record<string, string> = { dcf_fcff: "Valutazione DCF", multiples: "Multipli" };

export default function Home() {
  const wl = useLoad(() => api.watchlist(), []);
  const ai = useLoad(() => api.aiStatus(), []);
  const runs = useLoad(() => api.calcRuns({ limit: 8 }), []);
  return (
    <>
      <h1>Titoli seguiti</h1>
      <p className="muted">
        Elenco dalla watchlist (config/watchlist.json). I titoli con l&apos;emittente indicato si possono valutare.
      </p>
      <ErrorNote error={wl.error} />
      <div className="card">
        <table>
          <thead>
            <tr>
              <th>Titolo</th>
              <th>Valuta</th>
              <th>Fonti dei prezzi</th>
              <th>Indice per il beta</th>
              <th>Valutazione</th>
            </tr>
          </thead>
          <tbody>
            {(wl.data ?? []).map((w) => (
              <tr key={w.id}>
                <td>
                  <Link href={`/titolo/${encodeURIComponent(w.id)}`}>
                    <strong>{w.id}</strong>
                  </Link>
                </td>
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
