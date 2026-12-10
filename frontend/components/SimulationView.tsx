"use client";

import type { Data } from "plotly.js";
import Chart, { AXIS } from "@/components/Plot";
import type { SimResult } from "@/lib/api";
import { amount, num, pct } from "@/lib/format";

// Ordine fisso dei colori: i segnali hanno i colori della serie, i confronti restano grigi.
const STYLE: Record<string, { color: string; dash?: "dash" | "dot"; width: number }> = {
  dcf: { color: "#257de0", width: 2 },
  storia: { color: "#f47230", width: 2 },
  ciclo: { color: "#00b894", width: 2 },
  qualita_andamento: { color: "#f2a600", width: 2 },
  indice_SPY: { color: "#4d4d4d", dash: "dash", width: 2 },
  indice_VWRL: { color: "#6a4ce2", dash: "dash", width: 2 },
  pesi_uguali: { color: "#8a8a8a", dash: "dot", width: 2 },
};

function signed(x: number | null | undefined, d = 1): string {
  if (x === null || x === undefined) return "n.d.";
  return `${x > 0 ? "+" : ""}${pct(x, d)}`;
}

export function SimulationView({
  results,
  capital,
  best,
}: {
  results: SimResult[];
  capital: number;
  best?: string | null;
}) {
  if (!results.length) return null;
  const data: Data[] = results.map((r) => {
    const st = STYLE[r.key] ?? { color: "#8a8a8a", width: 2 };
    return {
      type: "scatter",
      mode: "lines",
      name: `${r.label} (${signed(r.annual_return)} l'anno)`,
      x: r.points.map((p) => p.as_of),
      y: r.points.map((p) => p.value),
      line: { color: st.color, width: st.width, dash: st.dash },
      hovertemplate: `${r.label}<br>%{x|%b %Y}: %{y:,.0f} €<extra></extra>`,
    };
  });
  return (
    <>
      <Chart
        data={data}
        layout={{
          height: 380,
          margin: { l: 84, r: 16, t: 16, b: 44 },
          xaxis: { ...AXIS },
          yaxis: { ...AXIS, title: { text: "Valore del portafoglio (€)" }, tickformat: ",.0f" },
          legend: { orientation: "h", y: -0.15 },
          hovermode: "x unified",
          shapes: [
            {
              type: "line",
              xref: "paper",
              x0: 0,
              x1: 1,
              y0: capital,
              y1: capital,
              line: { color: "#d6d6d2", width: 1 },
            },
          ],
        }}
      />
      <table className="small">
        <thead>
          <tr>
            <th>Portafoglio</th>
            <th style={{ textAlign: "right" }}>Valore finale</th>
            <th style={{ textAlign: "right" }}>Rendimento totale</th>
            <th style={{ textAlign: "right" }} title="Rendimento composto medio per anno (CAGR), costi inclusi">
              Rendimento annualizzato
            </th>
            <th style={{ textAlign: "right" }} title="Perdita massima dal punto piu' alto, a fine mese">
              Calo massimo
            </th>
            <th style={{ textAlign: "right" }}>Operazioni</th>
            <th style={{ textAlign: "right" }}>Costi</th>
            <th style={{ textAlign: "right" }} title="Quota media del portafoglio rimasta in liquidita'">
              Liquidita' media
            </th>
          </tr>
        </thead>
        <tbody>
          {results.map((r) => (
            <tr key={r.key} style={r.key === best ? { fontWeight: 650 } : undefined}>
              <td>
                <span
                  aria-hidden
                  style={{
                    display: "inline-block",
                    width: 14,
                    height: 0,
                    borderTop: `2px ${STYLE[r.key]?.dash === "dot" ? "dotted" : STYLE[r.key]?.dash ? "dashed" : "solid"} ${STYLE[r.key]?.color ?? "#8a8a8a"}`,
                    marginRight: 6,
                    verticalAlign: "middle",
                  }}
                />
                {r.label}
                {r.key === best ? " (segnale migliore)" : ""}
              </td>
              <td style={{ textAlign: "right" }}>{amount(r.end_value, "EUR")}</td>
              <td style={{ textAlign: "right" }}>{signed(r.total_return)}</td>
              <td style={{ textAlign: "right" }}>{signed(r.annual_return)}</td>
              <td style={{ textAlign: "right" }}>{pct(r.max_drawdown, 1)}</td>
              <td style={{ textAlign: "right" }}>{num(r.trades, 0)}</td>
              <td style={{ textAlign: "right" }}>{amount(r.costs_eur, "EUR")}</td>
              <td style={{ textAlign: "right" }}>{pct(r.avg_cash_share, 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">
        Ogni segnale parte con {amount(capital, "EUR")} in liquidita' (che non rende nulla). A ogni fine mese compra il
        2,5% del portafoglio per ogni titolo con il segnale attivo, fino al 10% per titolo, alla seduta successiva;
        rivende ogni acquisto dopo 12 mesi. Commissione 0,10% con minimo 2,50 € per ordine, cambio BCE, dividendi
        reinvestiti, niente tasse. Gli indici di riferimento (S&P 500 e FTSE All-World, tramite i loro ETF a rendimento totale) e la watchlist a pesi uguali sono comprati all'inizio e tenuti. Titoli di
        oggi, quindi senza quelli usciti dal listino: il passato e' piu' favorevole del vero. Non e' una promessa di
        rendimento e non e' consulenza finanziaria.
      </p>
    </>
  );
}
