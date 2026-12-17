"use client";

import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type WhyMovedText } from "@/lib/api";
import { num, pct } from "@/lib/format";

function sp(x: number | null | undefined): string {
  return x == null ? "-" : `${x > 0 ? "+" : ""}${pct(x)}`;
}

const CAUSE: Record<string, string> = {
  mercato: "il mercato",
  settore: "il settore",
  titolo: "il titolo stesso",
};

/** Movimento diviso in mercato, settore e titolo, con due righe dell'AI su richiesta (ADR 0082). */
export default function WhyMovedView({
  id,
  asOf,
}: {
  id: string;
  asOf?: string;
}) {
  const d = useLoad(() => api.whyMoved(id, asOf), [id, asOf]);
  const [text, setText] = useState<Record<number, WhyMovedText>>({});
  const [busy, setBusy] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  if (d.error) return <ErrorNote error={d.error} />;
  if (!d.data) return null;
  const w = d.data;
  if (w.stato !== "ok" || !w.periodi)
    return <p className="muted">Non calcolabile: {w.motivo}.</p>;
  const ask = (g: number) => {
    setBusy(g);
    setErr(null);
    api
      .whyMovedExplain(id, g)
      .then((t) => setText({ ...text, [g]: t }))
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(null));
  };
  return (
    <div>
      <div style={{ overflowX: "auto" }}>
        <table className="small">
          <thead>
            <tr>
              <th>Periodo</th>
              <th className="num">Movimento</th>
              <th className="num">Mercato ({w.mercato})</th>
              <th className="num">
                Settore{w.settore ? ` (${w.settore})` : ""}
              </th>
              <th className="num">Titolo</th>
              <th>Causa principale</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {w.periodi.map((p) => (
              <tr key={p.giorni}>
                <td>
                  {p.giorni === 1
                    ? "Ultimo giorno"
                    : `Ultimi ${p.giorni} giorni`}
                </td>
                <td className="num">{sp(p.movimento)}</td>
                <td className="num">{sp(p.mercato)}</td>
                <td className="num">{sp(p.settore)}</td>
                <td
                  className="num"
                  title={
                    p.z_titolo == null ? undefined : `z = ${num(p.z_titolo, 1)}`
                  }
                >
                  {sp(p.titolo)}
                  {p.insolito ? " (insolito)" : ""}
                </td>
                <td>{CAUSE[p.causa_principale]}</td>
                <td>
                  <button
                    className="secondary"
                    onClick={() => ask(p.giorni)}
                    disabled={busy !== null}
                  >
                    {busy === p.giorni ? "..." : "Spiegalo"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ErrorNote error={err} />
      {Object.entries(text).map(([g, t]) => (
        <p key={g}>
          <strong>{g === "1" ? "Ultimo giorno" : `Ultimi ${g} giorni`}:</strong>{" "}
          {t.testo ?? t.nota}
          <span className="small muted">
            {" "}
            ({t.riusato ? "già calcolato" : `costo ${num(t.costo_usd, 4)} $`})
          </span>
        </p>
      ))}
      {w.notizie.length ? (
        <details>
          <summary className="small">
            Notizie dell&apos;ultimo mese ({w.notizie.length})
          </summary>
          <ul className="small">
            {w.notizie.map((n, i) => (
              <li key={i}>
                {n.giorno}: {n.titolo}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      <p className="small muted">
        Sensibilità al mercato {num(w.beta_mercato ?? 0, 2)}
        {w.beta_settore != null ? `, al settore ${num(w.beta_settore, 2)}` : ""}
        . {w.nota}
      </p>
    </div>
  );
}
