"use client";

import Link from "next/link";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { dateTime } from "@/lib/format";

const MODEL_LABEL: Record<string, string> = { dcf_fcff: "Valutazione DCF", multiples: "Multipli", backtest: "Backtest", screener: "Screener" };

export default function Calcoli() {
  const runs = useLoad(() => api.calcRuns({ limit: 200 }), []);
  return (
    <>
      <h1>Storico dei calcoli</h1>
      <p className="muted">Ogni valutazione resta salvata con i dati di partenza e un&apos;impronta degli input.</p>
      <ErrorNote error={runs.error} />
      <div className="card">
        <table>
          <thead>
            <tr>
              <th>N.</th>
              <th>Tipo</th>
              <th>Titolo</th>
              <th>Dati noti al</th>
              <th>Eseguito</th>
            </tr>
          </thead>
          <tbody>
            {(runs.data ?? []).map((r) => (
              <tr key={r.id}>
                <td>
                  <Link href={r.model_name === "backtest" || r.model_name === "screener" ? `/${r.model_name}/${r.id}` : `/calcoli/${r.id}`}>{r.id}</Link>
                </td>
                <td>{MODEL_LABEL[r.model_name] ?? r.model_name}</td>
                <td>{r.instrument}</td>
                <td>{r.as_of?.slice(0, 10)}</td>
                <td>{dateTime(r.started_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
