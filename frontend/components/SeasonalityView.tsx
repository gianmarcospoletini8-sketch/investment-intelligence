"use client";

import type { Data } from "plotly.js";
import { ErrorNote, useLoad } from "@/components/bits";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

const p = (x: number | null) => (x == null ? "-" : pct(x));

/** Mesi migliori e peggiori e "sell in May", con test corretti per le 12 prove (ADR 0124). */
export default function SeasonalityView({
  id,
  asOf,
}: {
  id: string;
  asOf?: string;
}) {
  const d = useLoad(() => api.seasonality(id, asOf), [id, asOf]);
  const s = d.data;
  if (d.error) return <ErrorNote error={d.error} />;
  if (!s) return <p className="muted small">Caricamento...</p>;
  const may = s.sell_in_may;
  return (
    <>
      <p>
        <strong>{s.verdetto}</strong>.{" "}
        <span className="small muted">
          {s.mesi_osservati} mesi dal {s.dal ?? "-"} ({s.anni} anni).
        </span>
      </p>
      <Chart
        data={[
          {
            type: "bar",
            x: s.per_mese.map((m) => m.nome.slice(0, 3)),
            y: s.per_mese.map((m) => (m.media == null ? null : m.media * 100)),
            marker: {
              color: s.per_mese.map((m) =>
                m.significativo ? "#c2410c" : SERIES_1,
              ),
            },
            hovertemplate: "%{x}: media %{y:.2f}%<extra></extra>",
          } as Data,
        ]}
        layout={{
          height: 220,
          xaxis: AXIS,
          yaxis: { ...AXIS, title: { text: "media %" } },
          showlegend: false,
        }}
      />
      <table>
        <thead>
          <tr>
            <th>Mese</th>
            <th>Anni</th>
            <th>Media</th>
            <th>Mediana</th>
            <th>Anni positivi</th>
            <th>p corretto</th>
          </tr>
        </thead>
        <tbody>
          {s.per_mese.map((m) => (
            <tr key={m.mese}>
              <td>{m.nome}</td>
              <td>{m.anni}</td>
              <td>{p(m.media)}</td>
              <td>{p(m.mediana)}</td>
              <td>{p(m.quota_positivi)}</td>
              <td>
                {m.p_corretto == null ? "-" : num(m.p_corretto, 3)}
                {m.significativo ? " *" : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small">
        &quot;Sell in May&quot; su {may.anni.length} anni: maggio-ottobre in
        media {p(may.media_maggio_ottobre)}, novembre-aprile{" "}
        {p(may.media_novembre_aprile)}
        {may.p == null ? "" : `, p = ${num(may.p, 3)}`}
        {may.significativo
          ? " (differenza significativa)"
          : " (differenza non distinguibile dal caso)"}
        .
      </p>
      {s.avvisi.length ? (
        <p className="small muted">{s.avvisi.join(" · ")}</p>
      ) : null}
      <p className="small muted">{s.nota}</p>
    </>
  );
}
