"use client";

import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

const STATE: Record<string, string> = {
  basso:
    "Premio basso: le azioni sono care rispetto alle obbligazioni indicizzate all'inflazione",
  nella_media: "Premio nella media storica",
  alto: "Premio alto: le azioni sono convenienti rispetto alle obbligazioni indicizzate all'inflazione",
  non_valutabile: "Non valutabile",
};

/** Premio al rischio implicito dell'S&P 500 (ADR 0076). */
export default function RiskPremiumCard() {
  const { data, error } = useLoad(() => api.riskPremium(), []);
  if (error) return <ErrorNote error={error} />;
  if (!data) return null;
  const hist = data.storico ?? [];
  return (
    <div>
      <p>
        <strong>{STATE[data.stato]}</strong>
        {data.motivo ? `: ${data.motivo}` : ""}
        {data.giorno ? ` (giorno ${data.giorno})` : ""}.
      </p>
      {data.rendimento_atteso_reale != null ? (
        <div className="tiles">
          <Tile
            k="Rendimento atteso reale delle azioni"
            v={pct(data.rendimento_atteso_reale)}
            sub={`1 / CAPE ${num(data.cape_oggi ?? 0, 1)}${data.cape_portato_a_oggi ? "" : ` (CAPE di ${data.cape_mese})`}`}
          />
          <Tile
            k="Treasury 10 anni reale (TIPS)"
            v={data.tasso_reale_10a == null ? "-" : pct(data.tasso_reale_10a)}
          />
          <Tile
            k="Premio al rischio"
            v={data.premio == null ? "-" : pct(data.premio)}
            sub={
              data.percentile_storico != null && data.media_storica != null
                ? `più alto del ${pct(data.percentile_storico, 0)} dei mesi, media ${pct(data.media_storica)}`
                : undefined
            }
          />
          <Tile
            k="Contro il Treasury nominale"
            v={data.premio_nominale == null ? "-" : pct(data.premio_nominale)}
            sub={
              data.tasso_nominale_10a == null
                ? undefined
                : `Treasury 10 anni ${pct(data.tasso_nominale_10a)}`
            }
          />
        </div>
      ) : null}
      {hist.length ? (
        <TimeChart
          data={[
            {
              x: hist.map((r) => r.mese),
              y: hist.map((r) => r.premio * 100),
              type: "scatter",
              mode: "lines",
              line: { color: SERIES_1 },
              name: "Premio al rischio",
            },
          ]}
          layout={{
            xaxis: AXIS,
            yaxis: { ...AXIS, title: { text: "premio, punti %" } },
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
