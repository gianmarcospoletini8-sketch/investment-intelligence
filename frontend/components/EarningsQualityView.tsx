"use client";

import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

/** Piotroski, Sloan e Beneish anno per anno (ADR 0123). */
export default function EarningsQualityView({
  id,
  asOf,
}: {
  id: string;
  asOf?: string;
}) {
  const d = useLoad(() => api.earningsQuality(id, asOf), [id, asOf]);
  const q = d.data;
  if (d.error) return <ErrorNote error={d.error} />;
  if (!q) return <p className="muted small">Caricamento...</p>;
  if (!q.anni.length)
    return (
      <p className="muted small">
        Servono almeno due bilanci annuali consecutivi.
      </p>
    );
  const last = q.ultimo!;
  const p = last.piotroski;
  const verdict =
    p.punteggio >= q.soglie.piotroski_solido
      ? "solido"
      : p.punteggio <= q.soglie.piotroski_debole
        ? "debole"
        : "nella media";
  return (
    <>
      <p>
        Esercizio {last.esercizio}: Piotroski{" "}
        <strong>
          {p.punteggio}/{p.calcolabili}
        </strong>{" "}
        ({p.parziale ? "parziale" : verdict}), accantonamenti di Sloan{" "}
        <strong>{last.sloan == null ? "-" : pct(last.sloan)}</strong>
        {last.sloan != null && last.sloan > q.soglie.sloan_alto
          ? " (alti)"
          : ""}
        , Beneish{" "}
        <strong>
          {last.beneish.m_score == null
            ? "non calcolabile"
            : num(last.beneish.m_score, 2)}
        </strong>
        {last.beneish.sopra_soglia
          ? " (sopra la soglia: leggere il bilancio)"
          : ""}
        .
      </p>
      <ul className="plain small">
        {p.segnali.map((s) => (
          <li key={s.chiave}>
            {s.ok == null ? "–" : s.ok ? "✓" : "✗"} {s.nome}
          </li>
        ))}
      </ul>
      <table>
        <thead>
          <tr>
            <th>Esercizio</th>
            <th>Piotroski</th>
            <th>Sloan</th>
            <th>Beneish</th>
          </tr>
        </thead>
        <tbody>
          {q.anni.map((y) => (
            <tr key={y.esercizio}>
              <td>{y.esercizio}</td>
              <td>
                {y.piotroski.punteggio}/{y.piotroski.calcolabili}
              </td>
              <td>{y.sloan == null ? "-" : pct(y.sloan)}</td>
              <td className="small">
                {y.beneish.m_score == null ? (
                  <span className="muted">
                    mancano {y.beneish.mancano.join(", ")}
                  </span>
                ) : (
                  num(y.beneish.m_score, 2)
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">{q.nota}</p>
    </>
  );
}
