"use client";

import type { Data } from "plotly.js";
import { useState } from "react";
import Chart, { AXIS } from "@/components/Plot";
import type { SimResult } from "@/lib/api";
import { amount, num, pct } from "@/lib/format";

type Style = { color: string; dash?: "dash" | "dot"; width: number };

// Ordine fisso dei colori: le regole di vendita (o i segnali, nelle tarature vecchie) hanno i
// colori della serie, i riferimenti restano tratteggiati.
const RULE_STYLE: Record<string, Style> = {
  "12_mesi": { color: "#257de0", width: 2 },
  segnale_spento: { color: "#f47230", width: 2 },
  sopra_bull: { color: "#00b894", width: 2 },
  protezione: { color: "#f2a600", width: 2 },
};
const SIGNAL_STYLE: Record<string, Style> = {
  dcf: { color: "#257de0", width: 2 },
  storia: { color: "#f47230", width: 2 },
  ciclo: { color: "#00b894", width: 2 },
  qualita_andamento: { color: "#f2a600", width: 2 },
};
const REF_STYLE: Record<string, Style> = {
  indice_SPY: { color: "#4d4d4d", dash: "dash", width: 2 },
  indice_VWRL: { color: "#6a4ce2", dash: "dash", width: 2 },
  pesi_uguali: { color: "#8a8a8a", dash: "dot", width: 2 },
};
const GRAY: Style = { color: "#8a8a8a", width: 2 };

function signed(x: number | null | undefined, d = 1): string {
  if (x === null || x === undefined) return "n.d.";
  return `${x > 0 ? "+" : ""}${pct(x, d)}`;
}

function styleOf(r: SimResult): Style {
  if (r.exit_rule) return RULE_STYLE[r.exit_rule] ?? GRAY;
  return REF_STYLE[r.key] ?? SIGNAL_STYLE[r.key] ?? GRAY;
}

function Swatch({ s }: { s: Style }) {
  return (
    <span
      aria-hidden
      style={{
        display: "inline-block",
        width: 14,
        height: 0,
        borderTop: `2px ${s.dash === "dot" ? "dotted" : s.dash ? "dashed" : "solid"} ${s.color}`,
        marginRight: 6,
        verticalAlign: "middle",
      }}
    />
  );
}

export function SimulationView({
  results,
  capital,
  best,
  signalLabels,
  ruleLabels,
}: {
  results: SimResult[];
  capital: number;
  best?: string | null;
  signalLabels: Record<string, string>;
  ruleLabels?: Record<string, string>;
}) {
  const withRules = results.some((r) => r.exit_rule);
  const signals = [...new Set(results.map((r) => r.buy_signal).filter((x): x is string => !!x))];
  const [sel, setSel] = useState<string>(best && signals.includes(best) ? best : (signals[0] ?? ""));
  if (!results.length) return null;

  const shown = withRules ? results.filter((r) => !r.buy_signal || r.buy_signal === sel) : results;
  const name = (r: SimResult) =>
    r.exit_rule && ruleLabels?.[r.exit_rule] ? ruleLabels[r.exit_rule] : r.label;
  const data: Data[] = shown.map((r) => {
    const st = styleOf(r);
    return {
      type: "scatter",
      mode: "lines",
      name: `${name(r)} (${signed(r.annual_return)} l'anno)`,
      x: r.points.map((p) => p.as_of),
      y: r.points.map((p) => p.value),
      line: { color: st.color, width: st.width, dash: st.dash },
      hovertemplate: `${name(r)}<br>%{x|%b %Y}: %{y:,.0f} €<extra></extra>`,
    };
  });
  const rules = ruleLabels ? Object.keys(ruleLabels) : [];
  const cell = (s: string, rule: string) => results.find((r) => r.buy_signal === s && r.exit_rule === rule);

  return (
    <>
      {withRules ? (
        <label>
          Segnale di acquisto{" "}
          <select value={sel} onChange={(e) => setSel(e.target.value)}>
            {signals.map((s) => (
              <option key={s} value={s}>
                {signalLabels[s] ?? s}
                {s === best ? " (migliore)" : ""}
              </option>
            ))}
          </select>
        </label>
      ) : null}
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
            {withRules ? (
              <th style={{ textAlign: "right" }} title="Mesi medi tra acquisto e vendita (aperti: fino alla fine)">
                Possesso medio
              </th>
            ) : null}
            <th style={{ textAlign: "right" }}>Costi</th>
            <th style={{ textAlign: "right" }} title="Quota media del portafoglio rimasta in liquidita'">
              Liquidita' media
            </th>
          </tr>
        </thead>
        <tbody>
          {shown.map((r) => (
            <tr key={r.key} style={!withRules && r.key === best ? { fontWeight: 650 } : undefined}>
              <td>
                <Swatch s={styleOf(r)} />
                {name(r)}
                {!withRules && r.key === best ? " (segnale migliore)" : ""}
              </td>
              <td style={{ textAlign: "right" }}>{amount(r.end_value, "EUR")}</td>
              <td style={{ textAlign: "right" }}>{signed(r.total_return)}</td>
              <td style={{ textAlign: "right" }}>{signed(r.annual_return)}</td>
              <td style={{ textAlign: "right" }}>{pct(r.max_drawdown, 1)}</td>
              <td style={{ textAlign: "right" }}>{num(r.trades, 0)}</td>
              {withRules ? (
                <td style={{ textAlign: "right" }}>
                  {r.avg_hold_months == null ? "-" : `${num(r.avg_hold_months, 0)} mesi`}
                </td>
              ) : null}
              <td style={{ textAlign: "right" }}>{amount(r.costs_eur, "EUR")}</td>
              <td style={{ textAlign: "right" }}>{pct(r.avg_cash_share, 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {withRules ? (
        <>
          <h4>Tutti i segnali e tutte le regole di vendita</h4>
          <table className="small">
            <thead>
              <tr>
                <th>Segnale di acquisto</th>
                {rules.map((k) => (
                  <th key={k} style={{ textAlign: "right" }}>
                    {ruleLabels?.[k]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {signals.map((s) => {
                const top = Math.max(...rules.map((k) => cell(s, k)?.annual_return ?? -Infinity));
                return (
                  <tr key={s}>
                    <td>{signalLabels[s] ?? s}</td>
                    {rules.map((k) => {
                      const r = cell(s, k);
                      const isTop = r?.annual_return != null && r.annual_return === top;
                      return (
                        <td key={k} style={{ textAlign: "right", fontWeight: isTop ? 650 : undefined }}>
                          {signed(r?.annual_return)} l'anno
                          <div className="muted" style={{ fontWeight: 400 }}>
                            calo max {pct(r?.max_drawdown, 0)}
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </>
      ) : null}

      <p className="small muted">
        Ogni combinazione parte con {amount(capital, "EUR")} in liquidita' (che non rende nulla). A ogni fine mese compra
        il 2,5% del portafoglio per ogni titolo con il segnale attivo, fino al 10% per titolo, alla seduta successiva.
        {withRules
          ? " Vende con una delle quattro regole: dopo 12 mesi; quando il segnale si spegne, con un margine (DCF: prezzo sopra il valore Base; storia: tornato nella meta' bassa della sua storia; ciclo: oltre circa 25 volte gli utili medi; qualita' e andamento: andamento negativo o sotto la media a 200 giorni); quando il prezzo supera il valore Bull; oppure a -25% dal massimo raggiunto dopo l'acquisto."
          : " Rivende ogni acquisto dopo 12 mesi."}{" "}
        Commissione 0,10% con minimo 2,50 € per ordine, cambio BCE, dividendi reinvestiti, niente tasse. Gli indici di
        riferimento (S&P 500 e FTSE All-World, tramite i loro ETF a rendimento totale) e la watchlist a pesi uguali sono
        comprati all'inizio e tenuti. Titoli di oggi, quindi senza quelli usciti dal listino: il passato e' piu'
        favorevole del vero. Non e' una promessa di rendimento e non e' consulenza finanziaria.
      </p>
    </>
  );
}
