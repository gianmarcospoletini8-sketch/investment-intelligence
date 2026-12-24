"use client";

import { useState } from "react";
import PeriodPicker, { REVERSED } from "@/components/PeriodPicker";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type LiquidityChanges } from "@/lib/api";
import { num, pct } from "@/lib/format";
import { type Selection, indexRange, italianDate, reversed, windowFor } from "@/lib/periods";

function ch(x: number | null | undefined): string {
  return x == null ? "-" : `${x > 0 ? "+" : ""}${pct(x)}`;
}

function Row({
  name,
  level,
  unit,
  c,
}: {
  name: string;
  level: number | null | undefined;
  unit: string;
  c?: LiquidityChanges;
}) {
  return (
    <tr>
      <td>{name}</td>
      <td className="num">
        {level == null ? "-" : `${num(level, 0)} ${unit}`}
      </td>
      <td className="num">{ch(c?.["4_settimane"])}</td>
      <td className="num">{ch(c?.["13_settimane"])}</td>
      <td className="num">{ch(c?.["52_settimane"])}</td>
    </tr>
  );
}

/** Bilanci di Fed e BCE e liquidità netta della Fed (ADR 0080). */
export default function LiquidityCard() {
  const { data, error } = useLoad(() => api.centralBankLiquidity(), []);
  const [sel, setSel] = useState<Selection>({ preset: "10a" });
  if (error) return <ErrorNote error={error} />;
  if (!data) return null;
  if (!data.storico?.length)
    return <p className="muted">Non disponibile: {data.motivo}.</p>;
  const all = data.storico;
  const days = all.map((r) => r.giorno);
  const h = all.slice(...indexRange(days, windowFor(sel, days[days.length - 1])));
  return (
    <div>
      <p>
        <strong>
          {data.stato === "espansione"
            ? "Liquidità della Fed in espansione"
            : data.stato === "contrazione"
              ? "Liquidità della Fed in contrazione"
              : "Liquidità netta non calcolabile"}
        </strong>{" "}
        (settimana del {data.giorno}, variazione sulle 13 settimane).
      </p>
      <div style={{ overflowX: "auto" }}>
        <table className="small">
          <thead>
            <tr>
              <th></th>
              <th className="num">Livello</th>
              <th className="num">4 settimane</th>
              <th className="num">13 settimane</th>
              <th className="num">1 anno</th>
            </tr>
          </thead>
          <tbody>
            <Row
              name="Attivo della Fed"
              level={data.fed}
              unit="mld $"
              c={data.fed_variazioni}
            />
            <Row
              name="Liquidità netta della Fed"
              level={data.netta}
              unit="mld $"
              c={data.netta_variazioni}
            />
            <Row
              name={`Attivo della BCE (${data.bce_giorno ?? "-"})`}
              level={data.bce}
              unit="mld €"
              c={data.bce_variazioni}
            />
            <Row
              name="S&P 500 (SPY)"
              level={null}
              unit=""
              c={data.sp500_variazioni}
            />
          </tbody>
        </table>
      </div>
      <div style={{ marginTop: 16 }}>
        <PeriodPicker sel={sel} onChange={setSel} initial="10a" />
      </div>
      {reversed(sel) ? (
        <div className="notice">{REVERSED}</div>
      ) : !h.length ? (
        <div className="notice">
          Nessun dato in queste date: lo storico va dal {italianDate(days[0])} al {italianDate(days[days.length - 1])}.
        </div>
      ) : (
        <Chart
          data={[
            {
              x: h.map((r) => r.giorno),
              y: h.map((r) => r.netta),
              type: "scatter",
              mode: h.length < 30 ? "lines+markers" : "lines",
              line: { color: SERIES_1 },
              name: "Liquidità netta Fed (mld $)",
            },
            {
              x: h.map((r) => r.giorno),
              y: h.map((r) => r.sp500),
              type: "scatter",
              mode: h.length < 30 ? "lines+markers" : "lines",
              line: { color: "#f47230" },
              name: "SPY",
              yaxis: "y2",
            },
          ]}
          layout={{
            xaxis: AXIS,
            yaxis: { ...AXIS, title: { text: "mld $" } },
            yaxis2: {
              ...AXIS,
              overlaying: "y",
              side: "right",
              title: { text: "SPY" },
            },
            margin: { l: 56, r: 64, t: 40, b: 44 },
            legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom" },
          }}
        />
      )}
      <p className="small muted">
        I bilanci escono una volta a settimana: il grafico ha un punto a settimana, quindi il periodo più breve è 1 mese.
      </p>
      <p className="small muted">
        {data.nota} {data.regole}
      </p>
    </div>
  );
}
