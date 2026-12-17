"use client";

import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";

const LEVEL: Record<string, { text: string; color: string }> = {
  rosso: { text: "rosso: campanello grave negli ultimi 3 anni", color: "#c62828" },
  giallo: { text: "giallo: da tenere d'occhio", color: "#e65100" },
  verde: { text: "verde: nessun campanello", color: "#2e7d32" },
  non_valutabile: { text: "non valutabile", color: "#555" },
};

function day(iso: string): string {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}

/** Campanelli d'allarme nei depositi SEC (ADR 0067): ritardi, riesposizioni, revisore. */
export default function RedFlagsView({ id, asOf }: { id: string; asOf?: string }) {
  const d = useLoad(() => api.redFlags(id, asOf), [id, asOf]);
  const lv = d.data ? LEVEL[d.data.livello] : null;
  return (
    <div>
      <ErrorNote error={d.error} />
      {d.data && lv ? (
        <>
          <p>
            Livello <strong style={{ color: lv.color }}>{lv.text}</strong>
            {d.data.livello === "non_valutabile" ? ` (${d.data.motivo})` : null}.
          </p>
          {d.data.livello !== "non_valutabile" ? (
            <p className="small muted">
              Letti {d.data.depositi_letti} depositi SEC dal {d.data.dal ? day(d.data.dal) : "-"} (ultimi{" "}
              {d.data.anni} anni).
            </p>
          ) : null}
          {d.data.campanelli.length ? (
            <table>
              <thead>
                <tr>
                  <th>Data</th>
                  <th>Campanello</th>
                  <th>Gravità</th>
                  <th>Perché conta</th>
                </tr>
              </thead>
              <tbody>
                {d.data.campanelli.map((c) => (
                  <tr key={`${c.codice}-${c.data}`}>
                    <td>{day(c.data)}</td>
                    <td>
                      {c.url ? (
                        <a href={c.url} target="_blank" rel="noreferrer">
                          {c.voce}
                        </a>
                      ) : (
                        c.voce
                      )}{" "}
                      <span className="small muted">({c.codice})</span>
                    </td>
                    <td style={{ color: c.gravita === "grave" ? "#c62828" : "#e65100" }}>{c.gravita}</td>
                    <td className="small">{c.perche}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
          <details>
            <summary className="small">Cosa viene controllato</summary>
            <ul className="small">
              {d.data.regole.map((r) => (
                <li key={r.codice}>
                  {r.voce} ({r.codice}, {r.gravita}): {r.perche}
                </li>
              ))}
            </ul>
          </details>
          <p className="small muted">{d.data.nota}</p>
        </>
      ) : null}
    </div>
  );
}
