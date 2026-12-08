"use client";

import type { Data } from "plotly.js";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import { Tile, Warnings } from "@/components/bits";
import type { StressReport, StressScenario } from "@/lib/api";
import { num, pct } from "@/lib/format";

// Benchmark = slot 2 della sequenza categoriale (arancio), come nella sezione Rischio.
const SERIES_2 = "#f47230";

const KIND: Record<StressScenario["kind"], string> = {
  storico: "Crisi passata",
  mercato: "Ipotesi: mercato",
  cambio: "Ipotesi: cambio",
  tassi: "Ipotesi: tassi",
};

const FACTOR: Record<string, { label: string; help: string }> = {
  "Mkt-RF": { label: "Mercato", help: "1 = si muove come il mercato azionario" },
  SMB: { label: "Dimensione", help: "positivo = piu' simile alle societa' piccole" },
  HML: { label: "Valore", help: "positivo = titoli 'value', negativo = 'growth'" },
  RMW: { label: "Redditivita'", help: "positivo = societa' molto redditizie" },
  CMA: { label: "Investimenti", help: "positivo = societa' che investono poco" },
  Mom: { label: "Momentum", help: "positivo = titoli saliti negli ultimi 12 mesi" },
};

function eur(x: number | null) {
  return x === null ? "-" : `${num(x, 0)} EUR`;
}

function ImpactChart({ scenarios }: { scenarios: StressScenario[] }) {
  const ok = scenarios.filter((s) => s.impact !== null).reverse();
  if (!ok.length) return null;
  const names = ok.map((s) => s.name);
  const data: Data[] = [
    {
      type: "bar",
      orientation: "h",
      name: "Portafoglio di oggi",
      y: names,
      x: ok.map((s) => s.impact),
      marker: { color: SERIES_1 },
      hovertemplate: "%{y}: %{x:.1%}<extra>portafoglio</extra>",
    },
  ];
  if (ok.some((s) => s.benchmark_move !== null)) {
    data.push({
      type: "bar",
      orientation: "h",
      name: "Benchmark",
      y: names,
      x: ok.map((s) => s.benchmark_move),
      marker: { color: SERIES_2 },
      hovertemplate: "%{y}: %{x:.1%}<extra>benchmark</extra>",
    });
  }
  return (
    <Chart
      data={data}
      layout={{
        height: 70 + ok.length * 46,
        barmode: "group",
        bargap: 0.35,
        bargroupgap: 0.1,
        hovermode: "closest",
        legend: { orientation: "h", y: 1.12, x: 0 },
        margin: { l: 16, r: 16, t: 16, b: 44 },
        xaxis: { ...AXIS, tickformat: ".0%", zeroline: true, title: { text: "effetto sul patrimonio", standoff: 8 } },
        yaxis: { ...AXIS, automargin: true },
      }}
    />
  );
}

function ScenarioRows({ s }: { s: StressScenario }) {
  const sens = s.kind === "mercato" || s.kind === "tassi";
  return (
    <details>
      <summary className="small">Dettaglio per titolo</summary>
      <table className="small">
        <thead>
          <tr>
            <th>Titolo</th>
            <th className="num">Peso</th>
            {sens ? <th className="num">{s.kind === "mercato" ? "Beta" : "Sensibilita' (per punto)"}</th> : null}
            {sens ? <th className="num">Errore standard</th> : null}
            <th className="num">Movimento</th>
            <th className="num">Effetto sul patrimonio</th>
          </tr>
        </thead>
        <tbody>
          {s.rows.map((r) => (
            <tr key={r.instrument}>
              <td>
                <strong>{r.instrument}</strong>
              </td>
              <td className="num">{pct(r.weight)}</td>
              {sens ? <td className="num">{num(r.sensitivity, 2)}</td> : null}
              {sens ? <td className="num">{num(r.std_error, 2)}</td> : null}
              <td className="num">{r.move === null ? <span className="muted">senza dati</span> : pct(r.move)}</td>
              <td className="num">{pct(r.contribution, 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

export default function StressView({ s, reason }: { s: StressReport | null | undefined; reason?: string | null }) {
  if (s === undefined)
    return <p className="muted small">Portafoglio calcolato prima delle prove di stress: premi Ricostruisci.</p>;
  if (s === null) return <p className="muted small">Prove di stress non disponibili: {reason ?? "motivo non indicato"}.</p>;
  const c = s.concentration;
  const f = s.factors;
  return (
    <>
      <p className="small muted">
        Cosa succederebbe al portafoglio di oggi ({eur(s.nav_eur)}) se si ripetesse una crisi passata o se mercato, cambio e
        tassi facessero un movimento brusco. Sono ipotesi sul passato, non previsioni.
      </p>
      <ImpactChart scenarios={s.scenarios} />
      <table className="small">
        <thead>
          <tr>
            <th>Scenario</th>
            <th className="num">Effetto</th>
            <th className="num">In euro</th>
            <th className="num">Benchmark</th>
            <th className="num">Copertura</th>
          </tr>
        </thead>
        <tbody>
          {s.scenarios.map((x) => (
            <tr key={`${x.kind}-${x.name}`}>
              <td>
                <span className="muted">{KIND[x.kind]}</span> <strong>{x.name}</strong>
                {x.start && x.end ? (
                  <span className="muted">
                    {" "}
                    ({x.start} / {x.end})
                  </span>
                ) : null}
                {x.reason ? (
                  <div className="muted">Non calcolabile: {x.reason}.</div>
                ) : (
                  <>
                    <div className="muted">{x.assumption}</div>
                    {x.notes.map((n) => (
                      <div key={n} className="muted">
                        {n}
                      </div>
                    ))}
                    <ScenarioRows s={x} />
                  </>
                )}
              </td>
              <td className="num">
                <strong>{pct(x.impact)}</strong>
              </td>
              <td className="num">{eur(x.impact_eur)}</td>
              <td className="num">{pct(x.benchmark_move)}</td>
              <td className="num">{pct(x.coverage, 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">
        Crisi passate: pesi di oggi applicati ai rendimenti in euro tra il picco e il minimo del S&amp;P 500; un titolo che
        allora non era quotato (o di cui non abbiamo i prezzi) resta fuori e la copertura scende. Copertura = quota
        dell&apos;investito con dati nello scenario.
      </p>
      <h3>Concentrazione</h3>
      <div className="tiles">
        <Tile
          k="Titoli effettivi"
          v={num(c.effective_positions, 1)}
          sub={`su ${num(c.positions, 0)} posizioni (inverso dell'indice di Herfindahl)`}
        />
        <Tile k="Posizione piu' grande" v={pct(c.largest[1])} sub={c.largest[0]} />
        <Tile k="Prime tre posizioni" v={pct(c.top3_share)} sub="quota del patrimonio" />
      </div>
      {c.over_limit.length ? (
        <p className="small">
          Oltre la soglia indicativa per titolo: {c.over_limit.map(([k, v]) => `${k} ${pct(v)}`).join(", ")}.
        </p>
      ) : null}
      <h3>Esposizione ai fattori</h3>
      {f ? (
        <>
          <p className="small muted">
            Rendimenti mensili del portafoglio di oggi, convertiti in dollari, sui fattori Fama-French 5 + momentum (
            {f.region === "US" ? "USA" : "Europa"}) dal {f.start} al {f.end}: {num(f.regression.months, 0)} mesi, R
            quadro {num(f.regression.r_squared, 2)}.
          </p>
          <table className="small">
            <thead>
              <tr>
                <th>Fattore</th>
                <th className="num">Beta</th>
                <th className="num">t</th>
                <th>Come si legge</th>
              </tr>
            </thead>
            <tbody>
              {f.regression.betas.map((b) => (
                <tr key={b.name}>
                  <td>{FACTOR[b.name]?.label ?? b.name}</td>
                  <td className="num">
                    {Math.abs(b.t_stat) >= 2 ? <strong>{num(b.value, 2)}</strong> : num(b.value, 2)}
                  </td>
                  <td className="num">{num(b.t_stat, 1)}</td>
                  <td className="muted">{FACTOR[b.name]?.help}</td>
                </tr>
              ))}
              <tr>
                <td>Alfa (annuo)</td>
                <td className="num">{pct(f.regression.alpha_annual)}</td>
                <td className="num">{num(f.regression.alpha_monthly.t_stat, 1)}</td>
                <td className="muted">rendimento non spiegato dai fattori</td>
              </tr>
            </tbody>
          </table>
          <p className="small muted">
            In grassetto i beta con |t| almeno 2 (statisticamente diversi da zero). Errori standard di Newey-West.
          </p>
          <Warnings items={f.regression.warnings} title="Note sui fattori" />
        </>
      ) : (
        <p className="small muted">Non disponibile: {s.factors_reason}.</p>
      )}
      <Warnings items={s.notes} title="Note sulle prove di stress" />
    </>
  );
}
