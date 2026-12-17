"use client";

import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { pct } from "@/lib/format";

/** Verifica dei numeri scritti dall'AI, ultimi 90 giorni (ADR 0081). */
export default function AiNumberCheck() {
  const { data, error } = useLoad(() => api.aiNumberCheck(), []);
  if (error) return <ErrorNote error={error} />;
  if (!data) return null;
  return (
    <div>
      <div className="tiles">
        <Tile
          k={`Frasi controllate in ${data.giorni} giorni`}
          v={String(data.frasi_controllate)}
        />
        <Tile
          k="Frasi con numeri che non tornavano"
          v={String(data.frasi_con_errori)}
          sub={
            data.quota_errori == null
              ? undefined
              : `${pct(data.quota_errori)} del totale, tolte prima di mostrarle`
          }
        />
      </div>
      {data.lavori.length ? (
        <table className="small">
          <thead>
            <tr>
              <th>Lavoro</th>
              <th className="num">Testi</th>
              <th className="num">Frasi</th>
              <th className="num">Con errori</th>
              <th className="num">Quota</th>
            </tr>
          </thead>
          <tbody>
            {data.lavori.map((l) => (
              <tr key={l.tipo}>
                <td>{l.nome}</td>
                <td className="num">{l.testi}</td>
                <td className="num">{l.frasi_controllate}</td>
                <td className="num">{l.frasi_con_errori}</td>
                <td className="num">
                  {l.quota_errori == null ? "-" : pct(l.quota_errori)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="muted">
          Nessun testo AI negli ultimi {data.giorni} giorni.
        </p>
      )}
      {data.esempi.length ? (
        <>
          <h3>Ultimi numeri che non tornavano</h3>
          <ul className="small">
            {data.esempi.map((e, i) => (
              <li key={i}>
                {e.quando.slice(0, 10)}, {e.tipo}, {e.titolo}: {e.regola} (
                {e.dettaglio})
              </li>
            ))}
          </ul>
        </>
      ) : null}
      <p className="small muted">{data.nota}</p>
    </div>
  );
}
