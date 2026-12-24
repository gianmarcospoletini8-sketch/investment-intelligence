"use client";

import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

/** Probabilità di recessione USA a 12 mesi dalla curva dei tassi (ADR 0077). */
export default function RecessionCard() {
  const { data, error } = useLoad(() => api.recession(), []);
  if (error) return <ErrorNote error={error} />;
  if (!data) return null;
  if (data.stato !== "ok" || !data.mese_completo)
    return <p className="muted">Non disponibile: {data.motivo}.</p>;
  const m = data.mese_completo;
  const hist = (data.storico ?? []).slice(-360);
  return (
    <div>
      <div className="tiles">
        <Tile
          k={`Recessione entro ${m.per_il_mese}`}
          v={pct(m.probabilita, 1)}
          sub={`spread di ${m.mese}: ${num(m.spread, 2)} punti`}
        />
        {data.mese_in_corso ? (
          <Tile
            k={`Mese in corso (${data.mese_in_corso.mese}, parziale)`}
            v={pct(data.mese_in_corso.probabilita, 1)}
            sub={`spread ${num(data.mese_in_corso.spread, 2)} punti`}
          />
        ) : null}
        <Tile
          k="Massimo degli ultimi 12 mesi"
          v={pct(data.massimo_12_mesi ?? 0, 1)}
        />
      </div>
      {data.curva_invertita ? (
        <p className="warn-text">
          Curva invertita: il titolo a 3 mesi rende più del Treasury a 10 anni.
        </p>
      ) : null}
      {hist.length ? (
        <TimeChart
          data={[
            {
              x: hist.map((r) => r.mese),
              y: hist.map((r) => r.probabilita * 100),
              type: "scatter",
              mode: "lines",
              line: { color: SERIES_1 },
              name: "Probabilità a 12 mesi",
            },
          ]}
          layout={{
            xaxis: AXIS,
            yaxis: {
              ...AXIS,
              title: { text: "% probabilità" },
              range: [0, 100],
            },
            showlegend: false,
          }}
        />
      ) : null}
      <p className="small muted">
        {data.nota} {data.regole}
      </p>
    </div>
  );
}
