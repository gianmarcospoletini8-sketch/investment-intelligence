"use client";

import Link from "next/link";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type SensitivityData } from "@/lib/api";
import { pct } from "@/lib/format";

const ORDER = ["mercato", "tassi", "petrolio", "dollaro"] as const;

function cell(t: SensitivityData["titoli"][number], f: (typeof ORDER)[number]) {
  const it = t.items.find((i) => i.factor === f);
  if (!it) return <td className="muted">-</td>;
  const color = !it.reliable ? "#888" : it.move >= 0 ? "#2e7d32" : "#c62828";
  return (
    <td title={`pendenza ${it.beta.toFixed(3)}, t ${it.t.toFixed(1)}${it.reliable ? "" : " (debole)"}`}>
      <span style={{ color }}>{pct(it.move, 1)}</span>
      {it.reliable ? "" : " *"}
    </td>
  );
}

/** Tabella delle sensibilita': movimento del titolo per uno shock tipico (ADR 0062). */
export function SensitivityTable({ d, links = true }: { d: SensitivityData; links?: boolean }) {
  return (
    <div>
      <table>
        <thead>
          <tr>
            <th>Titolo</th>
            {ORDER.map((f) => (
              <th key={f}>{d.etichette[f]}</th>
            ))}
            <th>Settimane</th>
          </tr>
        </thead>
        <tbody>
          {d.titoli.map((t) => (
            <tr key={t.instrument}>
              <td>{links ? <Link href={`/titolo/${encodeURIComponent(t.instrument)}`}>{t.instrument}</Link> : t.instrument}</td>
              {t.items.length ? (
                ORDER.map((f) => cell(t, f))
              ) : (
                <td colSpan={4} className="small muted">
                  {t.reason}
                </td>
              )}
              <td>{t.weeks}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">
        Movimento in euro del titolo per ogni shock, a parità del resto (tassi, petrolio e dollaro a parità di mercato).
        Con * le stime statisticamente deboli (|t| &lt; 2). Per i titoli in dollari la colonna del dollaro comprende la
        conversione in euro. {d.note.join(" ")} {d.avvertenza}
      </p>
    </div>
  );
}

export default function SensitivityView({ id, asOf }: { id: string; asOf?: string }) {
  const d = useLoad(() => api.sensitivities([id], asOf), [id, asOf]);
  return (
    <div>
      <ErrorNote error={d.error} />
      {d.data ? <SensitivityTable d={d.data} links={false} /> : null}
    </div>
  );
}
