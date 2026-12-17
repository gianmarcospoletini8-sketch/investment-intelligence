"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";

const STATO: Record<string, { text: string; color: string }> = {
  da_fare: { text: "da fare", color: "#e65100" },
  ok: { text: "a posto", color: "#2e7d32" },
  info: { text: "promemoria", color: "#555" },
};

export default function FineAnno() {
  const r = useLoad(() => api.yearEnd(), []);
  const key = r.data ? `iip-fine-anno-${r.data.anno}` : null;
  const [done, setDone] = useState<Record<string, boolean>>({});
  useEffect(() => {
    if (!key) return;
    try {
      setDone(JSON.parse(window.localStorage.getItem(key) ?? "{}") as Record<string, boolean>);
    } catch {
      setDone({});
    }
  }, [key]);
  const toggle = (k: string) => {
    const next = { ...done, [k]: !done[k] };
    setDone(next);
    if (key) window.localStorage.setItem(key, JSON.stringify(next));
  };
  return (
    <>
      <h1>Revisione di fine anno{r.data ? ` ${r.data.anno}` : ""}</h1>
      <p className="muted">
        Lista guidata per dicembre: minusvalenze in scadenza, ribilanciamento, bollo o IVAFE, diario e obiettivi. A
        dicembre arriva anche un promemoria su Telegram. Le spunte restano solo in questo browser.
      </p>
      <ErrorNote error={r.error} />
      {r.data ? (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>Fatto</th>
                <th>Voce</th>
                <th>Stato</th>
                <th>Dettaglio</th>
              </tr>
            </thead>
            <tbody>
              {r.data.voci.map((v) => (
                <tr key={v.chiave} style={done[v.chiave] ? { opacity: 0.5 } : undefined}>
                  <td>
                    <input type="checkbox" checked={!!done[v.chiave]} onChange={() => toggle(v.chiave)} />
                  </td>
                  <td>
                    <Link href={v.pagina}>{v.titolo}</Link>
                  </td>
                  <td style={{ color: STATO[v.stato].color }}>{STATO[v.stato].text}</td>
                  <td className="small">{v.dettaglio}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small muted">{r.data.avvertenza}</p>
        </div>
      ) : null}
    </>
  );
}
