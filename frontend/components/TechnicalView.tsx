"use client";

import type { Data, Layout } from "plotly.js";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import { Warnings } from "@/components/bits";
import type { Indicator, Technical } from "@/lib/api";
import { num, pct } from "@/lib/format";
import { indexRange, type Window } from "@/lib/periods";

// Ordine fisso delle tinte categoriali (palette validata: blu, arancio, acqua).
const SERIES_2 = "#f47230";
const SERIES_3 = "#00b894";
const NEUTRAL = "#8a8a86";
const BAND = "rgba(138,138,134,0.14)";

const PERCENT = new Set(["volatilita_20", "volatilita_60", "estremi_52s", "forza_relativa_52s"]);

function line(
  t: Technical,
  values: (number | null)[],
  name: string,
  color: string,
  yaxis: string,
  group: string,
  width = 2,
): Data {
  return {
    legendgroup: group,
    legendgrouptitle: { text: group },
    showlegend: group !== "RSI",
    type: "scatter",
    mode: "lines",
    x: t.dates,
    y: values,
    name,
    line: { color, width },
    yaxis,
    hovertemplate: `${name}: %{y:,.2f}<extra></extra>`,
    connectgaps: false,
  } as Data;
}

function fmt(ind: Indicator, v: number | null): string {
  if (v === null) return "-";
  if (ind.name === "obv") return num(v, 0);
  return PERCENT.has(ind.name) ? pct(v) : num(v, 2);
}

/** Il pezzo di serie da disegnare; la tabella sotto usa sempre la serie intera. */
function cut(t: Technical, w: Window): Technical {
  const [a, b] = indexRange(t.dates, w);
  return {
    ...t,
    dates: t.dates.slice(a, b),
    close: t.close.slice(a, b),
    indicators: t.indicators.map((i) => ({
      ...i,
      lines: Object.fromEntries(Object.entries(i.lines).map(([k, v]) => [k, v.slice(a, b)])),
    })),
  };
}

export default function TechnicalView({ t: full, window }: { t: Technical; window: Window }) {
  const t = cut(full, window);
  if (!full.dates.length) return <div className="notice">Nessun prezzo utilizzabile alla data.</div>;
  if (!t.dates.length) return <div className="notice">Nessun prezzo nell&apos;intervallo scelto.</div>;
  const get = (n: string) => t.indicators.find((i) => i.name === n)!;
  const boll = get("bollinger").lines;
  const macd = get("macd").lines;
  const data: Data[] = [
    {
      type: "scatter",
      mode: "lines",
      x: [...t.dates, ...[...t.dates].reverse()],
      y: [...boll.superiore, ...[...boll.inferiore].reverse()],
      fill: "toself",
      fillcolor: BAND,
      line: { width: 0 },
      name: "Bande di Bollinger 20, 2",
      legendgroup: "Prezzo",
      legendgrouptitle: { text: "Prezzo" },
      hoverinfo: "skip",
      yaxis: "y",
    } as Data,
    line(t, t.close, "Chiusura", SERIES_1, "y", "Prezzo"),
    line(t, get("sma_50").lines.sma, "Media 50", SERIES_2, "y", "Prezzo", 1.5),
    line(t, get("sma_200").lines.sma, "Media 200", SERIES_3, "y", "Prezzo", 1.5),
    line(t, get("rsi_14").lines.rsi, "RSI 14", SERIES_1, "y2", "RSI"),
    {
      type: "bar",
      x: t.dates,
      y: macd.istogramma,
      name: "Istogramma",
      legendgroup: "MACD 12-26-9",
      legendgrouptitle: { text: "MACD 12-26-9" },
      marker: { color: NEUTRAL },
      yaxis: "y3",
      hovertemplate: "Istogramma: %{y:,.3f}<extra></extra>",
    } as Data,
    line(t, macd.macd, "MACD", SERIES_1, "y3", "MACD 12-26-9"),
    line(t, macd.segnale, "Segnale", SERIES_2, "y3", "MACD 12-26-9"),
  ];
  const rsiLevels = [30, 70].map((y) => ({
    type: "line",
    xref: "paper",
    x0: 0,
    x1: 1,
    yref: "y2",
    y0: y,
    y1: y,
    line: { color: NEUTRAL, width: 1, dash: "dot" },
  })) as Partial<Layout>["shapes"];
  return (
    <>
      <Chart
        data={data}
        layout={{
          height: 720,
          hovermode: "x unified",
          bargap: 0.1,
          legend: { orientation: "h", y: 1.02, yanchor: "bottom", x: 0, traceorder: "grouped" },
          margin: { l: 56, r: 16, t: 110, b: 44 },
          xaxis: { ...AXIS, type: "date", anchor: "y3", showspikes: true, spikemode: "across", spikethickness: 1, spikecolor: "#999" },
          yaxis: { ...AXIS, domain: [0.46, 1], title: { text: `Prezzo (${t.valuta})` } },
          yaxis2: { ...AXIS, domain: [0.25, 0.41], range: [0, 100], title: { text: "RSI" } },
          yaxis3: { ...AXIS, domain: [0, 0.2], title: { text: "MACD" } },
          shapes: rsiLevels,
        }}
      />
      <p className="small muted">
        Prezzi {t.base_prezzi}, fonte {t.fonte}. Qualita&apos; della serie {num(t.qualita_serie.score, 2)} su 1.{" "}
        {t.regola_tempi.charAt(0).toUpperCase() + t.regola_tempi.slice(1)}. Linee tratteggiate RSI a 30 e 70.
      </p>
      <div style={{ overflowX: "auto" }}>
        <table className="small">
          <thead>
            <tr>
              <th>Indicatore</th>
              <th>Ultimo valore</th>
              <th>Stato</th>
              <th>Riferimento</th>
            </tr>
          </thead>
          <tbody>
            {t.indicators.map((ind) => (
              <tr key={ind.name}>
                <td>{ind.label}</td>
                <td>
                  {ind.reason
                    ? "-"
                    : Object.entries(ind.latest)
                        .map(([k, v]) => (Object.keys(ind.latest).length > 1 ? `${k.replace("_", " ")} ${fmt(ind, v)}` : fmt(ind, v)))
                        .join(" · ")}
                </td>
                <td>
                  {ind.reason ? (
                    <span className="muted">{ind.reason}</span>
                  ) : ind.latest_stable ? (
                    "stabile"
                  ) : (
                    <span title={`Stabile dal ${ind.stable_from ?? "-"}`}>in assestamento</span>
                  )}
                </td>
                <td className="muted">{ind.reference}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Warnings items={[...t.avvisi, ...t.qualita_serie.reasons]} title="Avvisi sui dati" />
    </>
  );
}
