"use client";

import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type SideColumn } from "@/lib/api";
import { num, pct } from "@/lib/format";

type Row = { label: string; get: (c: SideColumn) => string };

const p = (x: number | null | undefined) => (x == null ? "-" : pct(x));
const n = (x: number | null | undefined, d = 0) =>
  x == null ? "-" : num(x, d);

const ROWS: Row[] = [
  { label: "Valuta", get: (c) => c.valuta },
  { label: "Settore", get: (c) => c.settore ?? "-" },
  { label: "Rendimento 1 anno", get: (c) => p(c.rendimento_1a) },
  { label: "Rendimento 3 anni (annuo)", get: (c) => p(c.rendimento_3a) },
  { label: "Rendimento 5 anni (annuo)", get: (c) => p(c.rendimento_5a) },
  { label: "Volatilità 1 anno", get: (c) => p(c.volatilita_1a) },
  { label: "Perdita massima 5 anni", get: (c) => p(c.perdita_massima_5a) },
  { label: "Giudizio della scheda", get: (c) => c.scheda?.giudizio ?? "-" },
  { label: "Zona di prezzo", get: (c) => c.scheda?.zona ?? "-" },
  { label: "Qualità (0-100)", get: (c) => n(c.scheda?.qualita) },
  { label: "Prezzo (0-100)", get: (c) => n(c.scheda?.prezzo) },
  { label: "Rischio (0-100)", get: (c) => n(c.scheda?.rischio) },
  { label: "Distanza dal valore Base", get: (c) => p(c.scheda?.rialzo_base) },
  { label: "P/E", get: (c) => n(c.scheda?.pe, 1) },
  { label: "Rendimento FCF", get: (c) => p(c.scheda?.rendimento_fcf) },
  { label: "ROIC", get: (c) => p(c.scheda?.roic) },
  { label: "Margine operativo", get: (c) => p(c.scheda?.margine_operativo) },
  {
    label: "Debito netto / EBITDA",
    get: (c) => n(c.scheda?.debito_netto_ebitda, 1),
  },
];

/** Da 2 a 4 titoli o ETF uno accanto all'altro sugli stessi indicatori (ADR 0095). */
export default function SideBySideView({ options }: { options: string[] }) {
  const [picked, setPicked] = useState<string[]>(["", "", "", ""]);
  const ids = picked.filter((x) => x !== "");
  const unique = Array.from(new Set(ids));
  const ready = unique.length >= 2;
  const d = useLoad(
    () => (ready ? api.sideBySide(unique) : Promise.resolve(null)),
    [unique.join(",")],
  );
  const set = (i: number) => (e: React.ChangeEvent<HTMLSelectElement>) => {
    const next = [...picked];
    next[i] = e.target.value;
    setPicked(next);
  };
  const c = d.data;
  return (
    <div>
      <p>
        {picked.map((v, i) => (
          <select
            key={i}
            value={v}
            onChange={set(i)}
            style={{ marginRight: 8 }}
          >
            <option value="">{i < 2 ? "scegli" : "(facoltativo)"}</option>
            {options.map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </select>
        ))}
      </p>
      <ErrorNote error={d.error} />
      {c && (
        <>
          <div style={{ overflowX: "auto" }}>
            <table className="small">
              <thead>
                <tr>
                  <th></th>
                  {c.colonne.map((col) => (
                    <th key={col.id} className="num">
                      {col.id}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {ROWS.map((r) => (
                  <tr key={r.label}>
                    <td>{r.label}</td>
                    {c.colonne.map((col) => (
                      <td key={col.id} className="num">
                        {r.get(col)}
                      </td>
                    ))}
                  </tr>
                ))}
                {c.colonne.map((a) => (
                  <tr key={`corr-${a.id}`}>
                    <td>Correlazione con {a.id} (1 anno)</td>
                    {c.colonne.map((b) => (
                      <td key={b.id} className="num">
                        {n(c.correlazioni[a.id]?.[b.id], 2)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small">{c.nota}</p>
        </>
      )}
    </div>
  );
}
