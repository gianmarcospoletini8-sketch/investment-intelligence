"use client";

import { NatureBadge } from "@/components/bits";
import type { AnalystEstimates } from "@/lib/api";
import { amount, dateTime, money, num } from "@/lib/format";

// Stime degli analisti da Yahoo (ADR 0040): mostrate solo come confronto, mai usate nei calcoli.
export default function EstimatesView({ e }: { e: AnalystEstimates }) {
  const t = e.prezzo_obiettivo;
  if (!e.periodi.length && !t) {
    return (
      <p className="muted small">
        Nessuna stima salvata: arriva con l&apos;aggiornamento notturno (Yahoo non copre tutti i titoli).
      </p>
    );
  }
  return (
    <>
      <p className="small muted">
        <NatureBadge nature="estimate" /> {e.natura}. Fonte: {e.fonte}; aggiornate il {dateTime(e.aggiornato_al)}.
      </p>
      {e.periodi.length ? (
        <table>
          <thead>
            <tr>
              <th>Periodo</th>
              <th>Utile per azione (media, min-max)</th>
              <th>Ricavi (media, min-max)</th>
              <th>Analisti</th>
            </tr>
          </thead>
          <tbody>
            {e.periodi.map((p) => (
              <tr key={`${p.periodo}-${p.fine}`}>
                <td>
                  {p.periodo} al {p.fine}
                </td>
                <td>
                  {money(p.eps.avg, p.eps.valuta)}{" "}
                  <span className="muted small">
                    ({num(p.eps.low)} - {num(p.eps.high)})
                  </span>
                </td>
                <td>
                  {amount(p.ricavi.avg, p.ricavi.valuta)}{" "}
                  <span className="muted small">
                    ({amount(p.ricavi.low)} - {amount(p.ricavi.high)})
                  </span>
                </td>
                <td>{num(p.eps.analisti ?? p.ricavi.analisti, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      {t ? (
        <p className="small">
          Prezzo obiettivo al {t.data}: media {money(t.mean, t.valuta)}, mediana {money(t.median, t.valuta)}, intervallo{" "}
          {num(t.low)} - {num(t.high)}.{" "}
          <span className="muted">
            Un prezzo obiettivo e&apos; un&apos;opinione: confrontalo con la crescita implicita nel prezzo (DCF inverso) qui
            sotto.
          </span>
        </p>
      ) : null}
    </>
  );
}
