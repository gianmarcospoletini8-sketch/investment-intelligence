"use client";

// Analoghi storici (ADR 0127): i periodi passati con un percorso di prezzo simile agli ultimi
// mesi, cosa e' successo dopo e se e' diverso dal solito. Si calcola solo su richiesta.

import type { Data } from "plotly.js";
import { useState } from "react";
import { ErrorNote } from "@/components/bits";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import { api, type Analogs } from "@/lib/api";
import { num, pct } from "@/lib/format";

const GREY = "#b5b5ae";

export default function AnalogsView({
  id,
  asOf,
}: {
  id: string;
  asOf?: string;
}) {
  const [months, setMonths] = useState(24);
  const [after, setAfter] = useState(12);
  const [wide, setWide] = useState(false);
  const [out, setOut] = useState<Analogs | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setOut(
        await api.analogs(id, {
          mesi: months,
          dopo: after,
          esteso: wide,
          as_of: asOf,
        }),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const c = out?.confronto;
  return (
    <>
      <p className="small muted">
        Cerca nel passato i periodi in cui un titolo ha disegnato un percorso
        simile a quello di {id} negli ultimi mesi (per esempio NVIDIA oggi
        contro Cisco nel 2000) e mostra cosa è successo dopo, confrontato con
        tutti gli altri periodi.
      </p>
      <div className="actions">
        <label>
          Ultimi mesi{" "}
          <input
            type="number"
            min={6}
            max={60}
            value={months}
            onChange={(e) => setMonths(Number(e.target.value))}
            style={{ width: 60 }}
          />
        </label>
        <label>
          Mesi dopo{" "}
          <input
            type="number"
            min={1}
            max={36}
            value={after}
            onChange={(e) => setAfter(Number(e.target.value))}
            style={{ width: 60 }}
          />
        </label>
        <label>
          <input
            type="checkbox"
            checked={wide}
            onChange={(e) => setWide(e.target.checked)}
          />{" "}
          Anche l&apos;universo storico (più lento)
        </label>
        <button onClick={() => void run()} disabled={busy}>
          {busy ? "Ricerca..." : "Cerca analoghi"}
        </button>
      </div>
      <ErrorNote error={error} />
      {out ? (
        <>
          <p>
            {out.analoghi.length
              ? `${out.analoghi.length} analoghi su ${out.finestre_esaminate} finestre di ${out.titoli_esaminati} titoli.`
              : "Nessun periodo abbastanza simile (correlazione almeno 0,7)."}{" "}
            {c?.valutabile ? (
              <strong>
                Dopo {out.orizzonte_mesi} mesi: analoghi{" "}
                {pct(c.media_analoghi ?? null)} in media contro{" "}
                {pct(c.media_base ?? null)} di tutti i periodi (p ={" "}
                {num(c.p_a_caso ?? null, 3)}).{" "}
                {(c.p_a_caso ?? 1) < 0.05
                  ? "Differenza difficile da attribuire al caso."
                  : "Differenza compatibile con il caso: la somiglianza non dice nulla sul futuro."}
              </strong>
            ) : c?.motivo ? (
              <span className="muted">{c.motivo}.</span>
            ) : null}
          </p>
          {out.analoghi.length ? (
            <>
              <Chart
                data={[
                  ...out.analoghi.map(
                    (a) =>
                      ({
                        type: "scatter",
                        mode: "lines",
                        x: a.percorso.map((_, i) => i - out.finestra_mesi + 1),
                        y: a.percorso,
                        name: `${a.id} ${a.al}`,
                        line: { color: GREY, width: 1 },
                      }) as Data,
                  ),
                  {
                    type: "scatter",
                    mode: "lines",
                    x: out.percorso.map((_, i) => i - out.finestra_mesi + 1),
                    y: out.percorso,
                    name: `${id} oggi`,
                    line: { color: SERIES_1, width: 3 },
                  } as Data,
                ]}
                layout={{
                  height: 280,
                  xaxis: {
                    ...AXIS,
                    title: { text: "mesi (0 = fine finestra)" },
                  },
                  yaxis: { ...AXIS, title: { text: "base 100" } },
                  showlegend: false,
                }}
              />
              <table>
                <thead>
                  <tr>
                    <th>Titolo</th>
                    <th>Periodo</th>
                    <th>Somiglianza</th>
                    <th>Rendimento {out.orizzonte_mesi} mesi dopo</th>
                  </tr>
                </thead>
                <tbody>
                  {out.analoghi.map((a) => (
                    <tr key={`${a.id}-${a.al}`}>
                      <td>{a.id}</td>
                      <td>
                        {a.dal} → {a.al}
                      </td>
                      <td>{num(a.correlazione, 2)}</td>
                      <td>{pct(a.rendimento_dopo)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : null}
          {c?.valutabile ? (
            <p className="small muted">
              Positivi dopo: analoghi{" "}
              {pct(c.quota_positivi_analoghi ?? null, 0)}, tutti i periodi{" "}
              {pct(c.quota_positivi_base ?? null, 0)} su {c.finestre_base}{" "}
              finestre. Mann-Whitney p = {num(c.p_mann_whitney ?? null, 3)}.
            </p>
          ) : null}
          <p className="small muted">{out.nota}</p>
        </>
      ) : null}
    </>
  );
}
