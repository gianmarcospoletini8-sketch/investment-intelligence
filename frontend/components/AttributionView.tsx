"use client";

import type { Data } from "plotly.js";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import { Tile, Warnings } from "@/components/bits";
import type { AttributionReport } from "@/lib/api";
import { num, pct } from "@/lib/format";

// Coppia divergente: contributi positivi blu, negativi arancio; totali in grigio neutro.
const NEGATIVE = "#f47230";
const NEUTRAL = "#9a9a96";

const FACTOR: Record<string, string> = {
  "Mkt-RF": "Mercato",
  SMB: "Dimensione",
  HML: "Valore",
  RMW: "Redditivita'",
  CMA: "Investimenti",
  Mom: "Momentum",
};

function eur(x: number) {
  return `${num(x, 0)} EUR`;
}

function Waterfall({ b }: { b: NonNullable<AttributionReport["brinson"]> }) {
  const steps: [string, number][] = [
    ["Allocazione", b.allocation],
    ["Selezione", b.selection],
    ["Interazione", b.interaction],
    ["Costi, imposte, uscite", b.other],
  ];
  const data: Data[] = [
    {
      type: "waterfall",
      orientation: "v",
      measure: [...steps.map(() => "relative"), "total"],
      x: [...steps.map(([k]) => k), "Differenza dal benchmark"],
      y: [...steps.map(([, v]) => v), 0],
      text: [...steps.map(([, v]) => pct(v, 1)), pct(steps.reduce((a, [, v]) => a + v, 0), 1)],
      textposition: "outside",
      hovertemplate: "%{x}: %{y:.2%}<extra></extra>",
      increasing: { marker: { color: SERIES_1 } },
      decreasing: { marker: { color: NEGATIVE } },
      totals: { marker: { color: NEUTRAL } },
      connector: { line: { color: "#d6d6d2", width: 1 } },
    } as unknown as Data,
  ];
  return (
    <Chart
      data={data}
      layout={{
        height: 300,
        showlegend: false,
        margin: { l: 56, r: 16, t: 24, b: 48 },
        xaxis: { ...AXIS },
        yaxis: { ...AXIS, tickformat: ".0%", zeroline: true },
      }}
    />
  );
}

export default function AttributionView({
  a,
  reason,
  costsEur,
  taxesEur,
}: {
  a: AttributionReport | null | undefined;
  reason?: string | null;
  costsEur?: number;
  taxesEur?: number;
}) {
  if (a === undefined)
    return <p className="muted small">Portafoglio calcolato prima dell&apos;attribuzione: premi Ricostruisci.</p>;
  if (a === null) return <p className="muted small">Attribuzione non disponibile: {reason ?? "motivo non indicato"}.</p>;
  const p = a.performance;
  const b = a.brinson;
  const f = a.factors;
  const flowsTotal = p.flows.reduce((s, [, v]) => s + v, 0);
  return (
    <>
      <div className="tiles">
        <Tile
          k="Rendimento della strategia"
          v={pct(p.twr_annual)}
          sub={`annuo, ponderato nel tempo; ${pct(p.twr_total)} in ${num(p.years, 1)} anni`}
        />
        <Tile
          k="Rendimento dell'investitore"
          v={pct(p.mwr_annual)}
          sub={
            p.flows.length
              ? `annuo, ponderato per il denaro (${p.flows.length} movimenti, ${eur(flowsTotal)})`
              : "annuo, ponderato per il denaro: senza versamenti coincide con la strategia"
          }
        />
        <Tile
          k="Benchmark"
          v={pct(p.benchmark_twr_annual)}
          sub={p.benchmark_twr_total === null ? "nessun benchmark" : `annuo; ${pct(p.benchmark_twr_total)} sul periodo`}
        />
        <Tile
          k="Effetto cambio"
          v={pct(a.fx.total)}
          sub={
            a.fx.benchmark_total === null
              ? "parte del rendimento sul periodo dovuta ai cambi"
              : `parte del rendimento sul periodo dovuta ai cambi; benchmark ${pct(a.fx.benchmark_total)}`
          }
        />
      </div>
      <h3>Da dove viene la differenza dal benchmark</h3>
      {b ? (
        <>
          <p className="small muted">
            Brinson-Fachler per {b.by}, giorno per giorno con i pesi della sera prima, collegato sul periodo. Titoli del
            portafoglio {pct(b.portfolio_return)}, del benchmark {pct(b.benchmark_return)} (rendimenti sul periodo, in
            euro). Allocazione = quanto ha reso pesare i {b.by === "settore" ? "settori" : "blocchi"} diversamente dal
            benchmark; selezione = quanto hanno reso i titoli scelti dentro ogni {b.by === "settore" ? "settore" : "blocco"}{" "}
            rispetto a quelli del benchmark; interazione = le due cose insieme.
          </p>
          <Waterfall b={b} />
          <table className="small">
            <thead>
              <tr>
                <th>{b.by === "settore" ? "Settore" : "Blocco"}</th>
                <th className="num">Peso medio</th>
                <th className="num">Peso benchmark</th>
                <th className="num">Rendimento</th>
                <th className="num">Rend. benchmark</th>
                <th className="num">Allocazione</th>
                <th className="num">Selezione</th>
                <th className="num">Interazione</th>
                <th className="num">Totale</th>
              </tr>
            </thead>
            <tbody>
              {b.segments.map((s) => (
                <tr key={s.segment}>
                  <td>
                    <strong>{s.segment}</strong>
                  </td>
                  <td className="num">{pct(s.portfolio_weight)}</td>
                  <td className="num">{pct(s.benchmark_weight)}</td>
                  <td className="num">{pct(s.portfolio_return)}</td>
                  <td className="num">{pct(s.benchmark_return)}</td>
                  <td className="num">{pct(s.allocation, 2)}</td>
                  <td className="num">{pct(s.selection, 2)}</td>
                  <td className="num">{pct(s.interaction, 2)}</td>
                  <td className="num">
                    <strong>{pct(s.allocation + s.selection + s.interaction, 2)}</strong>
                  </td>
                </tr>
              ))}
              <tr>
                <td>
                  Costi, imposte, uscite dal listino, esecuzione
                  {costsEur !== undefined && taxesEur !== undefined ? (
                    <div className="muted">
                      nel periodo: imposte {eur(taxesEur)}, costi di negoziazione {eur(costsEur)} (quelli del benchmark
                      sono gia&apos; nel suo rendimento)
                    </div>
                  ) : null}
                </td>
                <td colSpan={7} />
                <td className="num">
                  <strong>{pct(b.other, 2)}</strong>
                </td>
              </tr>
            </tbody>
          </table>
          <p className="small muted">
            Gli effetti sommano esattamente alla differenza tra il rendimento effettivo del portafoglio e quello del
            benchmark sul periodo (non annuo).
          </p>
        </>
      ) : (
        <p className="small muted">Non disponibile: {a.brinson_reason}.</p>
      )}
      {Object.keys(a.fx.by_currency).length ? (
        <p className="small">
          Effetto cambio per valuta:{" "}
          {Object.entries(a.fx.by_currency)
            .map(([k, v]) => `${k} ${pct(v, 2)}`)
            .join(", ")}
          . Positivo = la valuta si e&apos; rafforzata contro l&apos;euro mentre avevi titoli in quella valuta.
        </p>
      ) : null}
      <h3>Quanto viene dai fattori di mercato</h3>
      {f ? (
        <>
          <p className="small muted">
            Rendimenti mensili realizzati del portafoglio (in dollari) sui fattori Fama-French 5 + momentum (
            {f.exposure.region === "US" ? "USA" : "Europa"}) dal {f.exposure.start} al {f.exposure.end},{" "}
            {num(f.exposure.regression.months, 0)} mesi. Contributo = beta x premio medio annuo del fattore nel periodo;
            sopra il tasso privo di rischio ({pct(f.risk_free_annual)} annuo).
          </p>
          <table className="small">
            <thead>
              <tr>
                <th>Fattore</th>
                <th className="num">Beta</th>
                <th className="num">t</th>
                <th className="num">Premio annuo</th>
                <th className="num">Contributo annuo</th>
              </tr>
            </thead>
            <tbody>
              {f.contributions.map((c) => (
                <tr key={c.factor}>
                  <td>{FACTOR[c.factor] ?? c.factor}</td>
                  <td className="num">{Math.abs(c.t_stat) >= 2 ? <strong>{num(c.beta, 2)}</strong> : num(c.beta, 2)}</td>
                  <td className="num">{num(c.t_stat, 1)}</td>
                  <td className="num">{pct(c.premium_annual)}</td>
                  <td className="num">{pct(c.contribution_annual, 2)}</td>
                </tr>
              ))}
              <tr>
                <td>Alfa (non spiegato)</td>
                <td colSpan={3} />
                <td className="num">
                  <strong>{pct(f.alpha_annual, 2)}</strong>
                </td>
              </tr>
            </tbody>
          </table>
          <p className="small muted">
            Somme semplici di medie mensili (x12), non composte: servono a confrontare le fonti, non a ricostruire il
            rendimento esatto. In grassetto i beta con |t| almeno 2.
          </p>
        </>
      ) : (
        <p className="small muted">Non disponibile: {a.factors_reason}.</p>
      )}
      <Warnings items={a.notes} title="Note sull'attribuzione" />
    </>
  );
}
