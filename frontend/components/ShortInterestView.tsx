"use client";

// Posizioni corte dalla rilevazione quindicinale delle borse USA, via Yahoo (ADR 0134).

import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

export default function ShortInterestView({
  id,
  asOf,
}: {
  id: string;
  asOf?: string;
}) {
  const d = useLoad(() => api.shortInterest(id, asOf), [id, asOf]);
  const s = d.data;
  if (d.error) return <ErrorNote error={d.error} />;
  if (!s) return <p className="muted small">Caricamento...</p>;
  const u = s.ultima;
  return (
    <>
      {u ? (
        <p>
          Livello <strong>{s.livello}</strong>: {num(u.shares / 1e6, 1)} milioni
          di azioni vendute allo scoperto al {u.data}
          {u.pct_float != null ? `, ${pct(u.pct_float)} del flottante` : ""}
          {u.days != null
            ? `, ${num(u.days, 1)} giorni di scambi per ricoprire`
            : ""}
          {s.variazione != null
            ? ` (${s.variazione >= 0 ? "+" : ""}${pct(s.variazione)} dalla rilevazione precedente)`
            : ""}
          .
          {s.vecchio ? (
            <span className="small muted"> Dato di oltre 45 giorni fa.</span>
          ) : null}
        </p>
      ) : (
        <p className="small muted">
          Nessuna rilevazione salvata: il dato arriva con l&apos;aggiornamento
          notturno (solo titoli USA).
        </p>
      )}
      {s.storico.length > 1 ? (
        <table>
          <thead>
            <tr>
              <th>Data</th>
              <th>Azioni corte (mln)</th>
              <th>% flottante</th>
              <th>Giorni per ricoprire</th>
            </tr>
          </thead>
          <tbody>
            {[...s.storico].reverse().map((r) => (
              <tr key={r.data}>
                <td>{r.data}</td>
                <td>{num(r.shares / 1e6, 1)}</td>
                <td>{r.pct_float != null ? pct(r.pct_float) : "-"}</td>
                <td>{r.days != null ? num(r.days, 1) : "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      <p className="small muted">{s.nota}</p>
    </>
  );
}
