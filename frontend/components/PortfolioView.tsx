"use client";

import type { Data } from "plotly.js";
import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import AttributionView from "@/components/AttributionView";
import ConstructionView from "@/components/ConstructionView";
import RiskView from "@/components/RiskView";
import StressView from "@/components/StressView";
import { Tile, Warnings } from "@/components/bits";
import type { Estimate, Holding, Portfolio } from "@/lib/api";
import { num, pct } from "@/lib/format";

// Ordine fisso delle tinte categoriali: portafoglio = slot 1 (blu), benchmark = slot 2 (arancio).
const SERIES_2 = "#f47230";

function range(e: Estimate | undefined, f: (x: number) => string) {
  if (!e || e.low === null || e.high === null) return null;
  return `intervallo 95%: ${f(e.low)} / ${f(e.high)}`;
}

function eur(x: number | null | undefined, decimals = 0) {
  const s = num(x, decimals);
  return s === "n.d." ? s : `${s} EUR`;
}

function ValueChart({ p }: { p: Portfolio }) {
  const data: Data[] = [
    {
      type: "scatter",
      mode: "lines",
      name: "Portafoglio",
      x: p.nav.map((x) => x[0]),
      y: p.nav.map((x) => x[1]),
      line: { color: SERIES_1, width: 2 },
      hovertemplate: "Portafoglio: %{y:,.0f} EUR<extra></extra>",
    },
  ];
  if (p.benchmark_nav.length) {
    data.push({
      type: "scatter",
      mode: "lines",
      name: "Benchmark",
      x: p.benchmark_nav.map((x) => x[0]),
      y: p.benchmark_nav.map((x) => x[1]),
      line: { color: SERIES_2, width: 2 },
      hovertemplate: "Benchmark: %{y:,.0f} EUR<extra></extra>",
    });
  }
  return (
    <TimeChart
      data={data}
      layout={{
        height: 320,
        hovermode: "x unified",
        showlegend: data.length > 1,
        legend: { orientation: "h", y: 1.08, x: 0 },
        separators: ",.",
        xaxis: { ...AXIS, type: "date" },
        yaxis: { ...AXIS, title: { text: "valore in euro", standoff: 12 }, tickformat: ",.0f", automargin: true },
      }}
    />
  );
}

function Exposure({ title, items }: { title: string; items: Record<string, number> }) {
  const rows = Object.entries(items);
  const max = Math.max(...rows.map(([, v]) => v), 0.0001);
  return (
    <div>
      <h3>{title}</h3>
      <table className="small">
        <tbody>
          {rows.map(([k, v]) => (
            <tr key={k}>
              <td style={{ width: "40%" }}>{k}</td>
              <td>
                <div
                  title={pct(v)}
                  style={{ background: SERIES_1, height: 10, borderRadius: 4, width: `${(v / max) * 100}%` }}
                />
              </td>
              <td className="num">{pct(v)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function quality(h: Holding) {
  if (h.quality === null) return <span className="muted">n.d.</span>;
  return (
    <span title={h.quality_reasons.join("; ")} style={h.below_threshold ? { color: "var(--bad)" } : undefined}>
      {num(h.quality, 2)}
    </span>
  );
}

export default function PortfolioView({ p }: { p: Portfolio }) {
  const s = p.stats;
  const m = p.summary;
  const costs = p.commission_eur + p.spread_eur + p.ftt_eur;
  return (
    <>
      <p className="small muted">
        Dal {p.start} al {p.end}, dati noti al {p.as_of.slice(0, 10)}.{" "}
        {p.mode === "quantita" ? "Quantita' comprate alla prima seduta e tenute." : "Pesi obiettivo con ribilanciamento."}{" "}
        Confidenza dei dati: <strong>{num(p.confidence, 2)}</strong> (media dei pesi per la qualita' delle serie).
      </p>
      <div className="tiles">
        <Tile k="Valore finale" v={eur(m.final_value_eur)} sub={`capitale iniziale ${eur(p.initial_capital_eur)}`} />
        <Tile
          k="Rendimento annuo"
          v={pct(s?.annual_return.value ?? m.annual_return)}
          sub={range(s?.annual_return, (x) => pct(x)) ?? p.stats_reason}
        />
        <Tile
          k="Volatilita' annua"
          v={pct(s?.annual_volatility.value ?? m.annual_volatility)}
          sub={range(s?.annual_volatility, (x) => pct(x))}
        />
        <Tile k="Massimo calo" v={pct(s?.max_drawdown.depth ?? m.max_drawdown)} />
        {p.benchmark ? (
          <Tile
            k="Differenza annua dal benchmark"
            v={pct(p.excess_return_annual)}
            sub={`benchmark ${pct(p.benchmark.annual_return)} l'anno, calo massimo ${pct(p.benchmark.max_drawdown)}`}
          />
        ) : null}
      </div>
      <ValueChart p={p} />
      <h3>Posizioni al {p.end}</h3>
      <table className="small">
        <thead>
          <tr>
            <th>Titolo</th>
            <th>Settore</th>
            <th className="num">Peso</th>
            <th className="num">Obiettivo</th>
            <th className="num">Valore</th>
            <th className="num">Quantita'</th>
            <th className="num">Prezzo</th>
            <th className="num">Plus/minus latente</th>
            <th className="num">Qualita' dati</th>
          </tr>
        </thead>
        <tbody>
          {p.holdings.map((h) => (
            <tr key={h.instrument}>
              <td>
                <strong>{h.instrument}</strong> <span className="muted">{h.currency}</span>
              </td>
              <td>{h.sector ?? <span className="muted">-</span>}</td>
              <td className="num">{pct(h.weight)}</td>
              <td className="num">{pct(h.target_weight)}</td>
              <td className="num">{eur(h.value_eur)}</td>
              <td className="num">{num(h.quantity, 2)}</td>
              <td className="num" title={h.price_date ? `chiusura del ${h.price_date}, fonte ${h.source}` : undefined}>
                {num(h.price, 2)} {h.currency}
              </td>
              <td className="num">{eur(h.unrealized_eur)}</td>
              <td className="num">{quality(h)}</td>
            </tr>
          ))}
          <tr>
            <td>
              <strong>Liquidita'</strong> <span className="muted">EUR</span>
            </td>
            <td />
            <td className="num">{pct(p.cash_weight)}</td>
            <td />
            <td className="num">{eur(p.cash_eur)}</td>
            <td colSpan={4} />
          </tr>
        </tbody>
      </table>
      <p className="small muted">
        Quantita' = valore / ultima chiusura della fonte (quote frazionarie). Con prezzi rettificati per gli split la
        quantita' e' in azioni di oggi. Plus/minus latente rispetto al costo fiscale, costi inclusi.
      </p>
      <div className="grid2">
        <Exposure title="Esposizione per settore" items={p.exposures.settore} />
        <Exposure title="Esposizione per valuta" items={p.exposures.valuta} />
        {p.exposures.paese ? <Exposure title="Esposizione per paese" items={p.exposures.paese} /> : null}
      </div>
      <h2 style={{ marginTop: 24 }}>Rendimento e attribuzione</h2>
      <AttributionView a={p.attribuzione} reason={p.attribuzione_reason} costsEur={costs} taxesEur={p.taxes_eur} />
      <h2 style={{ marginTop: 24 }}>Rischio</h2>
      <RiskView r={p.risk} reason={p.risk_reason} />
      <h2 style={{ marginTop: 24 }}>Prove di stress ed esposizioni</h2>
      <StressView s={p.stress} reason={p.stress_reason} />
      <h2 style={{ marginTop: 24 }}>Altri modi di pesare gli stessi titoli</h2>
      <ConstructionView c={p.costruzione} reason={p.costruzione_reason} />
      <h3>Costi e flussi</h3>
      <div className="tiles">
        <Tile k="Costi di negoziazione" v={eur(costs, 2)} sub={`commissioni ${eur(p.commission_eur, 2)}, spread ${eur(p.spread_eur, 2)}, imposta transazioni ${eur(p.ftt_eur, 2)}`} />
        <Tile k="Imposte" v={eur(p.taxes_eur, 2)} />
        <Tile k="Dividendi incassati" v={eur(p.dividends_eur, 2)} />
        <Tile
          k="Ribilanciamenti"
          v={num(p.rebalances.length, 0)}
          sub={`${num(p.skipped_within_band, 0)} date saltate perche' i pesi erano entro la soglia`}
        />
      </div>
      <Warnings items={p.avvisi} />
      <p className="small muted">{p.avvertenza}</p>
    </>
  );
}
