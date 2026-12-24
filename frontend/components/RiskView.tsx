"use client";

import type { Data } from "plotly.js";
import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import { Tile, Warnings } from "@/components/bits";
import type { RiskReport } from "@/lib/api";
import { num, pct } from "@/lib/format";

// Superamenti = slot 2 della sequenza categoriale (arancio), rendimenti in grigio neutro.
const SERIES_2 = "#f47230";
const NEUTRAL = "#9a9a96";

const METHOD: Record<string, { label: string; help: string }> = {
  storico: { label: "Storico", help: "perdite realmente accadute negli ultimi giorni, con i pesi di oggi" },
  normale: { label: "Normale", help: "ipotesi di rendimenti a campana, con media e covarianze del periodo" },
  ewma: { label: "EWMA", help: "come il normale, ma i giorni recenti pesano di piu' (lambda 0,94)" },
};

function eur(x: number) {
  return `${num(x, 0)} EUR`;
}

function BacktestChart({ series }: { series: [string, number, number][] }) {
  const hits = series.filter(([, r, v]) => -r > v);
  const data: Data[] = [
    {
      type: "scatter",
      mode: "markers",
      name: "Rendimento del giorno",
      x: series.map((s) => s[0]),
      y: series.map((s) => s[1]),
      marker: { color: NEUTRAL, size: 3 },
      hovertemplate: "%{x}: %{y:.2%}<extra></extra>",
    },
    {
      type: "scatter",
      mode: "lines",
      name: "VaR previsto (perdita)",
      x: series.map((s) => s[0]),
      y: series.map((s) => -s[2]),
      line: { color: SERIES_1, width: 2 },
      hovertemplate: "VaR: %{y:.2%}<extra></extra>",
    },
    {
      type: "scatter",
      mode: "markers",
      name: `Superamenti (${hits.length})`,
      x: hits.map((s) => s[0]),
      y: hits.map((s) => s[1]),
      marker: { color: SERIES_2, size: 8, line: { color: "#ffffff", width: 2 } },
      hovertemplate: "superamento %{x}: %{y:.2%}<extra></extra>",
    },
  ];
  return (
    <TimeChart
      data={data}
      layout={{
        height: 300,
        hovermode: "closest",
        legend: { orientation: "h", y: 1.12, x: 0 },
        xaxis: { ...AXIS, type: "date" },
        yaxis: { ...AXIS, title: { text: "rendimento giornaliero", standoff: 12 }, tickformat: ".1%", automargin: true },
      }}
    />
  );
}

export default function RiskView({ r, reason }: { r: RiskReport | null; reason: string | null }) {
  if (!r) return <p className="muted small">Misure di rischio non disponibili: {reason ?? "motivo non indicato"}.</p>;
  const level = pct(r.level, 1);
  const hist = r.measures.find((m) => m.method === "storico");
  const bt = r.backtest;
  return (
    <>
      <p className="small muted">
        Portafoglio di oggi ({eur(r.nav_eur)}) sui rendimenti in euro di {num(r.observations, 0)} sedute, dal {r.start} al{" "}
        {r.end}. VaR al {level}: la perdita di un giorno superata in media una volta ogni{" "}
        {num(1 / (1 - r.level), 0)} giorni. Expected Shortfall: la perdita media in quei giorni peggiori.
      </p>
      <div className="tiles">
        {hist ? (
          <Tile k={`VaR 1 giorno, ${level} (storico)`} v={pct(hist.var, 2)} sub={`circa ${eur(hist.var_eur)}`} />
        ) : null}
        {hist ? (
          <Tile k="Expected Shortfall (storico)" v={pct(hist.es, 2)} sub={`circa ${eur(hist.es_eur)}`} />
        ) : null}
        <Tile k="Volatilita' annua" v={pct(r.volatility_annual)} />
        <Tile k="Giorno peggiore del periodo" v={pct(r.worst_day[1], 2)} sub={r.worst_day[0]} />
      </div>
      <h3>Tre modi di stimarlo</h3>
      <table className="small">
        <thead>
          <tr>
            <th>Metodo</th>
            <th className="num">VaR</th>
            <th className="num">VaR in euro</th>
            <th className="num">Expected Shortfall</th>
            <th className="num">ES in euro</th>
            <th>Cosa assume</th>
          </tr>
        </thead>
        <tbody>
          {r.measures.map((m) => (
            <tr key={m.method}>
              <td>{METHOD[m.method]?.label ?? m.method}</td>
              <td className="num">{pct(m.var, 2)}</td>
              <td className="num">{eur(m.var_eur)}</td>
              <td className="num">{pct(m.es, 2)}</td>
              <td className="num">{eur(m.es_eur)}</td>
              <td className="muted">{METHOD[m.method]?.help}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">
        Se lo storico supera di molto il normale, le perdite reali hanno code piu&apos; pesanti della campana. Se l&apos;EWMA
        supera gli altri, il mercato e&apos; piu&apos; agitato adesso che in media.
      </p>
      <h3>Da dove viene il rischio</h3>
      <table className="small">
        <thead>
          <tr>
            <th>Titolo</th>
            <th className="num">Peso</th>
            <th className="num">Quota del rischio</th>
            <th />
            <th className="num">Volatilita&apos; del titolo</th>
          </tr>
        </thead>
        <tbody>
          {r.contributions.map((c) => (
            <tr key={c.instrument}>
              <td>
                <strong>{c.instrument}</strong>
              </td>
              <td className="num">{pct(c.weight)}</td>
              <td className="num">{pct(c.contribution)}</td>
              <td style={{ width: "30%" }}>
                <div
                  title={`peso ${pct(c.weight)}, rischio ${pct(c.contribution)}`}
                  style={{
                    background: SERIES_1,
                    height: 10,
                    borderRadius: 4,
                    width: `${Math.max(0, Math.min(1, c.contribution)) * 100}%`,
                  }}
                />
              </td>
              <td className="num">{pct(c.volatility_annual)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">
        Quota del rischio = contributo del titolo alla volatilita&apos; del portafoglio (scomposizione di Euler): un titolo
        con quota molto sopra il suo peso domina il rischio. Una quota negativa indica che il titolo lo riduce.
      </p>
      <h3>Il VaR avrebbe funzionato?</h3>
      {bt ? (
        <>
          <p className="small">
            Su {num(bt.days, 0)} giorni, con il VaR stimato ogni volta sui {num(bt.window, 0)} giorni precedenti, la perdita lo
            ha superato <strong>{num(bt.exceedances, 0)}</strong> volte (attese {num(bt.expected, 1)}). Esito:{" "}
            <strong>{bt.verdict}</strong>.
          </p>
          <BacktestChart series={bt.series} />
          <table className="small">
            <thead>
              <tr>
                <th>Test</th>
                <th>Domanda</th>
                <th className="num">p-value</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Kupiec (1995)</td>
                <td>Il numero di superamenti e&apos; quello atteso?</td>
                <td className="num">{num(bt.kupiec_p, 3)}</td>
              </tr>
              <tr>
                <td>Christoffersen (1998), indipendenza</td>
                <td>I superamenti arrivano isolati o a grappoli?</td>
                <td className="num">{num(bt.independence_p, 3)}</td>
              </tr>
              <tr>
                <td>Christoffersen, copertura condizionata</td>
                <td>Le due cose insieme</td>
                <td className="num">{num(bt.conditional_p, 3)}</td>
              </tr>
            </tbody>
          </table>
          <p className="small muted">p-value sotto 0,05: il modello va rivisto per quella domanda.</p>
        </>
      ) : (
        <p className="small muted">Verifica non disponibile: {r.backtest_reason}.</p>
      )}
      <Warnings items={r.notes} title="Note sulle misure di rischio" />
    </>
  );
}
