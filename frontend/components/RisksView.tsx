"use client";

import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { pct } from "@/lib/format";

/** Nuovi rischi nel 10-K rispetto all'anno prima (ADR 0072). */
export default function RisksView({ id, asOf }: { id: string; asOf?: string }) {
  const d = useLoad(() => api.risks(id, asOf), [id, asOf]);
  if (d.error) return <ErrorNote error={d.error} />;
  if (!d.data) return null;
  const r = d.data;
  if (r.stato !== "ok") return <p className="muted">Non valutabile: {r.motivo}.</p>;
  const growth = r.prima && r.dopo && r.prima.parole > 0 ? r.dopo.parole / r.prima.parole - 1 : null;
  return (
    <div>
      <p>
        10-K dell&apos;esercizio {r.dopo?.esercizio ?? "-"} contro {r.prima?.esercizio ?? "-"}:{" "}
        <strong>{r.quanti_nuovi}</strong> paragrafi nuovi, {r.quanti_rimossi} tolti
        {growth != null ? `, sezione ${growth >= 0 ? "+" : ""}${pct(growth, 0)} di parole` : ""}.
      </p>
      {r.riassunto ? (
        <>
          <p>
            <strong>Riassunto:</strong> {r.riassunto.sintesi}
          </p>
          <ul>
            {r.riassunto.nuovi.map((x) => (
              <li key={x.titolo}>
                <strong>{x.titolo}</strong>: {x.spiegazione}{" "}
                <span className="small muted">(paragrafi {x.paragrafi.join(", ")})</span>
              </li>
            ))}
          </ul>
          <p className="small muted">Riassunto scritto da {r.riassunto_modello} leggendo solo i paragrafi nuovi.</p>
        </>
      ) : r.quanti_nuovi ? (
        <p className="small muted">Riassunto AI non ancora disponibile: arriva con l&apos;aggiornamento notturno.</p>
      ) : null}
      {r.nuovi?.length ? (
        <details>
          <summary className="small">Paragrafi nuovi (testo originale)</summary>
          <ol className="small">
            {r.nuovi.map((p) => (
              <li key={p.n} value={p.n}>
                {p.testo}
              </li>
            ))}
          </ol>
        </details>
      ) : null}
      <p className="small muted">{r.nota}</p>
    </div>
  );
}
