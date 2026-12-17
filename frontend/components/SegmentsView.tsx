"use client";

import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

function big(x: number | null | undefined, ccy: string): string {
  if (x == null) return "-";
  if (Math.abs(x) >= 1e9) return `${num(x / 1e9, 1)} mld ${ccy}`;
  if (Math.abs(x) >= 1e6) return `${num(x / 1e6, 0)} mln ${ccy}`;
  return `${num(x, 0)} ${ccy}`;
}

/** Crescita per segmento dai bilanci SEC (ADR 0069). */
export default function SegmentsView({ id, asOf }: { id: string; asOf?: string }) {
  const d = useLoad(() => api.segments(id, asOf), [id, asOf]);
  const [axis, setAxis] = useState(0);
  if (d.error) return <ErrorNote error={d.error} />;
  if (!d.data) return null;
  if (!d.data.assi.length) return <p className="muted">Nessun dato per segmento: {d.data.motivo}.</p>;
  const ax = d.data.assi[Math.min(axis, d.data.assi.length - 1)];
  const year = ax.esercizi.at(-1)!;
  return (
    <div>
      {d.data.assi.length > 1 ? (
        <div className="actions">
          {d.data.assi.map((a, i) => (
            <button key={a.asse} onClick={() => setAxis(i)} disabled={i === axis}>
              {a.nome}
            </button>
          ))}
        </div>
      ) : null}
      <p>
        {ax.nome}, esercizio chiuso il {year}.{ax.piu_veloce ? ` Cresce di più: ${ax.piu_veloce}.` : ""}
        {ax.in_calo.length ? ` In calo: ${ax.in_calo.join(", ")}.` : ""}
      </p>
      <div style={{ overflowX: "auto" }}>
        <table className="small">
          <thead>
            <tr>
              <th>Voce</th>
              <th className="num">Ricavi</th>
              <th className="num">Peso</th>
              <th className="num">Ultimo anno</th>
              <th className="num">Media annua</th>
              <th className="num">Margine operativo</th>
            </tr>
          </thead>
          <tbody>
            {ax.membri.map((m) => (
              <tr key={m.membro}>
                <td title={m.membro}>{m.nome}</td>
                <td className="num">{big(m.ultimo, ax.valuta)}</td>
                <td className="num">{m.peso == null ? "-" : pct(m.peso, 0)}</td>
                <td className="num">{m.crescita_ultimo_anno == null ? "-" : pct(m.crescita_ultimo_anno)}</td>
                <td className="num" title={m.anni_media ? `su ${m.anni_media} anni` : undefined}>
                  {m.crescita_media_annua == null ? "-" : pct(m.crescita_media_annua)}
                </td>
                <td className="num">{m.margine_operativo == null ? "-" : pct(m.margine_operativo)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{d.data.nota}</p>
    </div>
  );
}
