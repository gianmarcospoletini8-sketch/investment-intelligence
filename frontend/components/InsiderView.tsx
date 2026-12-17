"use client";

import { useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num } from "@/lib/format";

const CODE: Record<string, string> = {
  P: "acquisto sul mercato",
  S: "vendita sul mercato",
  A: "assegnazione",
  M: "esercizio opzioni",
  F: "trattenute per tasse",
  G: "regalo",
};

/** Operazioni degli insider dai moduli SEC 4 e 5 (ADR 0125). */
export default function InsiderView({
  id,
  asOf,
}: {
  id: string;
  asOf?: string;
}) {
  const d = useLoad(() => api.insider(id, asOf), [id, asOf]);
  const x = d.data;
  if (d.error) return <p className="muted small">{d.error}</p>;
  if (!x) return <p className="muted small">Caricamento...</p>;
  if (!x.trimestri_letti.length) {
    return (
      <p className="muted small">
        Nessun trimestre ancora scaricato: arriva con l&apos;aggiornamento
        notturno, oppure subito con{" "}
        <code>docker compose run --rm worker iip insider</code>.
      </p>
    );
  }
  return (
    <>
      <p>
        <strong>{x.verdetto}</strong>.
      </p>
      <p className="small">
        Ultimi {x.mesi} mesi (dal {x.dal}): acquisti sul mercato{" "}
        {x.acquisti.operazioni} di {x.acquisti.insider} insider per{" "}
        {num(x.acquisti.controvalore, 0)} USD; vendite {x.vendite.operazioni} di{" "}
        {x.vendite.insider} insider per {num(x.vendite.controvalore, 0)} USD.
        {Object.keys(x.altre_operazioni).length
          ? ` Altre operazioni: ${Object.entries(x.altre_operazioni)
              .map(([k, v]) => `${k} ${v}`)
              .join(", ")}.`
          : ""}
      </p>
      {x.ultime.length ? (
        <div className="scroll-box">
          <table>
            <thead>
              <tr>
                <th>Data</th>
                <th>Chi</th>
                <th>Operazione</th>
                <th>Azioni</th>
                <th>Prezzo</th>
                <th>Controvalore</th>
                <th>Possedute dopo</th>
              </tr>
            </thead>
            <tbody>
              {x.ultime.map((r, i) => (
                <tr key={i}>
                  <td className="small nowrap">{r.data}</td>
                  <td className="small">
                    {r.owner_name}{" "}
                    <span className="muted">{r.title || r.relationship}</span>
                  </td>
                  <td className="small">
                    {CODE[r.code] ?? r.code}
                    {r.direct ? "" : " (indiretta)"}
                  </td>
                  <td>{r.shares == null ? "-" : num(r.shares, 0)}</td>
                  <td>{r.price == null ? "-" : num(r.price, 2)}</td>
                  <td>
                    {r.controvalore == null ? "-" : num(r.controvalore, 0)}
                  </td>
                  <td>{r.owned_after == null ? "-" : num(r.owned_after, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <p className="small muted">
        Trimestri letti: {x.trimestri_letti.join(", ")}. {x.nota}
      </p>
    </>
  );
}
