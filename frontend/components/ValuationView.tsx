"use client";
import type { Data } from "plotly.js";

import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import { NatureBadge, Tile, Warnings } from "@/components/bits";
import type { Valuation } from "@/lib/api";
import { amount, money, pct } from "@/lib/format";

const SCEN = ["bear", "base", "bull"] as const;
const SCEN_LABEL = { bear: "Bear", base: "Base", bull: "Bull" };

const INPUT_LABEL: Record<string, string> = {
  prezzo: "Prezzo per azione",
  ricavi: "Ricavi ultimo esercizio",
  debito_netto: "Debito netto (esclusi leasing)",
  azioni: "Azioni diluite",
  capitalizzazione: "Capitalizzazione",
  tasso_privo_di_rischio: "Tasso privo di rischio",
  beta: "Beta",
  aliquota: "Aliquota fiscale",
  dividendo_per_azione: "Dividendo per azione",
  crescita_dividendi_primo_stadio: "Crescita dividendi, primo stadio",
};
const PERCENT = new Set(["tasso_privo_di_rischio", "aliquota", "crescita_dividendi_primo_stadio"]);
const PER_SHARE = new Set(["prezzo", "dividendo_per_azione"]);
const BIG = new Set(["ricavi", "debito_netto", "capitalizzazione"]);

function fmtInput(name: string, value: number, ccy: string): string {
  if (PERCENT.has(name)) return pct(value);
  if (PER_SHARE.has(name)) return money(value, ccy);
  if (BIG.has(name)) return amount(value, ccy);
  if (name === "azioni") return amount(value);
  return value.toLocaleString("it-IT", { maximumFractionDigits: 4 });
}

function ScenarioChart({ v }: { v: Valuation }) {
  const price = v.scenarios.price?.value ?? v.inputs.prezzo?.value;
  const values = SCEN.map((s) => v.scenarios.results[s].value_per_share);
  return (
    <Chart
      data={[
        {
          type: "bar",
          x: SCEN.map((s) => SCEN_LABEL[s]),
          y: values,
          marker: { color: SERIES_1, cornerradius: 4 },
          width: 0.5,
          text: values.map((x) => money(x, v.currency)),
          textposition: "outside",
          cliponaxis: false,
          hovertemplate: "%{x}: %{text}<extra>valore DCF per azione</extra>",
          name: "Valore DCF per azione",
        } as Data,
      ]}
      layout={{
        height: 280,
        yaxis: { ...AXIS, title: { text: `${v.currency} per azione` }, rangemode: "tozero" },
        xaxis: { ...AXIS },
        showlegend: false,
        shapes: price
          ? [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: price, y1: price, line: { color: "#191919", width: 2, dash: "dash" } }]
          : [],
      }}
    />
  );
}

function SensitivityHeatmap({ v }: { v: Valuation }) {
  const price = v.scenarios.price?.value ?? v.inputs.prezzo?.value ?? 0;
  const { waccs, growths, grid } = v.sensitivity;
  // Divergente attorno al prezzo: blu sopra, rosso sotto, grigio vicino al prezzo.
  const finite = grid.flat().filter((x): x is number => x !== null);
  const span = Math.max(...finite.map((x) => Math.abs(x - price)), 1e-9);
  return (
    <Chart
      data={[
        {
          type: "heatmap",
          x: growths.map((g) => pct(g)),
          y: waccs.map((w) => pct(w)),
          z: grid,
          zmin: price - span,
          zmax: price + span,
          colorscale: [
            [0, "#c52a2b"],
            [0.5, "#efefef"],
            [1, "#1b64be"],
          ],
          text: grid.map((row) => row.map((x) => (x === null ? "n.d." : money(x, v.currency)))) as unknown as string[],
          texttemplate: "%{text}",
          hovertemplate: "WACC %{y}, crescita perpetua %{x}: %{text}<extra></extra>",
          xgap: 2,
          ygap: 2,
          showscale: false,
        } as Data,
      ]}
      layout={{
        height: 300,
        margin: { l: 72, r: 16, t: 16, b: 48 },
        xaxis: { ...AXIS, title: { text: "Crescita perpetua" }, type: "category" },
        yaxis: { ...AXIS, title: { text: "WACC" }, type: "category" },
      }}
    />
  );
}

export default function ValuationView({ v }: { v: Valuation }) {
  const base = v.scenarios.results.base;
  const price = v.scenarios.price ?? v.inputs.prezzo;
  const wi = v.wacc.inputs;
  const waccInputs: [string, string, typeof price | null | undefined][] = [
    ["Premio per il rischio azionario", "erp", wi.equity_risk_premium],
    ["Costo del debito prima delle imposte", "kd", wi.pre_tax_cost_of_debt],
  ];
  return (
    <div>
      <p className="muted small">
        Calcolo n. {v.calc_run_id} · dati noti al {v.request.as_of.slice(0, 10)} · ultimo esercizio {v.fiscal_year_end} ·
        valori in {v.currency}
      </p>
      <div className="tiles">
        <Tile k="Prezzo" v={money(price?.value, v.currency)} sub={price ? <NatureBadge nature={price.nature} /> : null} />
        <Tile
          k="Valore DCF, scenario Base"
          v={money(base.value_per_share, v.currency)}
          sub={<>differenza dal prezzo {pct(v.scenarios.upside.base)} · <span className="badge ipotesi">dipende dalle ipotesi</span></>}
        />
        <Tile k="WACC" v={pct(v.wacc.wacc)} sub={`costo del capitale ${pct(v.wacc.cost_of_equity)}`} />
        <Tile
          k="Crescita implicita nel prezzo"
          v={pct(v.implied_revenue_growth)}
          sub="DCF inverso: crescita annua dei ricavi che giustifica il prezzo"
        />
        {v.ddm ? <Tile k="DDM (dividendi)" v={money(v.ddm.value_per_share, v.currency)} sub={v.ddm.model} /> : null}
      </div>

      {v.market_implied ? <MarketImpliedBox m={v.market_implied} /> : null}

      <div className="grid2" style={{ marginTop: 16 }}>
        <div>
          <h3>Scenari Bear, Base e Bull</h3>
          <ScenarioChart v={v} />
          <p className="small muted">
            Barre: valore per azione del DCF in ogni scenario. Linea tratteggiata: prezzo di mercato{" "}
            {money((v.scenarios.price ?? v.inputs.prezzo)?.value, v.currency)}.
          </p>
          <table className="small">
            <thead>
              <tr>
                <th>Scenario</th>
                <th className="num">Crescita anno 1</th>
                <th className="num">Margine EBIT</th>
                <th className="num">Crescita perpetua</th>
                <th className="num">ROIC terminale</th>
                <th className="num">Valore terminale</th>
              </tr>
            </thead>
            <tbody>
              {SCEN.map((s) => {
                const r = v.scenarios.results[s];
                return (
                  <tr key={s}>
                    <td>{SCEN_LABEL[s]}</td>
                    <td className="num">{pct(r.assumptions.revenue_growth[0])}</td>
                    <td className="num">
                      {pct(r.assumptions.ebit_margin[0])} → {pct(r.assumptions.ebit_margin.at(-1))}
                    </td>
                    <td className="num">{pct(r.assumptions.terminal_growth)}</td>
                    <td className="num">{pct(r.assumptions.terminal_roic ?? r.assumptions.wacc)}</td>
                    <td className="num">{pct(r.terminal_share)} del valore</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="small muted">Le ipotesi degli scenari sono regole documentate, non previsioni: {base.assumptions.rationale}</p>
        </div>
        <div>
          <h3>Sensitivita' del valore Base</h3>
          <SensitivityHeatmap v={v} />
          <p className="small muted">Blu: sopra il prezzo; rosso: sotto il prezzo; grigio: vicino al prezzo.</p>
        </div>
      </div>

      <h3>Da dove vengono i numeri</h3>
      <table className="small">
        <thead>
          <tr>
            <th>Voce</th>
            <th className="num">Valore</th>
            <th>Natura</th>
            <th>Fonte</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(v.inputs).map(([name, inp]) => (
            <tr key={name}>
              <td>{INPUT_LABEL[name] ?? name.replaceAll("_", " ")}</td>
              <td className="num">{fmtInput(name, inp.value, v.currency)}</td>
              <td>
                <NatureBadge nature={inp.nature} />
              </td>
              <td>
                {inp.source}
                {inp.note ? <div className="muted">{inp.note}</div> : null}
              </td>
            </tr>
          ))}
          {waccInputs.map(([label, key, inp]) =>
            inp ? (
              <tr key={key}>
                <td>{label}</td>
                <td className="num">{pct(inp.value)}</td>
                <td>
                  <NatureBadge nature={inp.nature} />
                </td>
                <td>
                  {inp.source}
                  {inp.note ? <div className="muted">{inp.note}</div> : null}
                </td>
              </tr>
            ) : null,
          )}
        </tbody>
      </table>
      {v.ddm_reason ? <p className="small muted">DDM non calcolato: {v.ddm_reason}</p> : null}
      <Warnings items={v.warnings} />
    </div>
  );
}

function MarketImpliedBox({ m }: { m: NonNullable<Valuation["market_implied"]> }) {
  const rows: [string, number | null, number, string][] = [
    ["Crescita annua dei ricavi (10 anni)", m.revenue_growth, m.base_revenue_growth_avg, "media dello scenario Base"],
    ["Margine EBIT", m.ebit_margin, m.base_ebit_margin, "scenario Base"],
    ["WACC (rendimento atteso)", m.wacc, m.base_wacc, "scenario Base"],
  ];
  return (
    <div style={{ marginTop: 16 }}>
      <h3>Cosa sta assumendo il mercato</h3>
      <p className="small muted">
        Ogni riga cambia una sola ipotesi dello scenario Base, lasciando le altre come sono, finche&apos; il valore
        coincide con il prezzo di mercato. &quot;n.d.&quot;: nessun valore plausibile basta da solo.
      </p>
      <table className="small">
        <thead>
          <tr>
            <th>Ipotesi</th>
            <th className="num">Per giustificare il prezzo</th>
            <th className="num">Nel modello</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, implied, model, note]) => (
            <tr key={label}>
              <td>{label}</td>
              <td className="num">{implied === null ? "n.d." : pct(implied)}</td>
              <td className="num">
                {pct(model)} <span className="muted">({note})</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
