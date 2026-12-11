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
  solo_modello_etf: { color: "#008a17", dash: "dot", width: 2 },
  solo_modello_senza_filtro: { color: "#008a17", dash: "dot", width: 2 },
  solo_modello_forza: { color: "#008a17", dash: "dot", width: 2 },
  etf_pesi_uguali: { color: "#b0b0ab", dash: "dot", width: 2 },
};
// nel grafico, oltre alle regole: solo questi riferimenti (gli altri restano in tabella)
const CHART_REFS = new Set([
  "indice_SPY",
  "indice_VWRL",
  "solo_modello_etf",
  "solo_modello_senza_filtro",
  "solo_modello_forza",
]);
// le varianti del modello ETF da sole (senza titoli), confrontate in una tabella a parte
const SOLO_KEYS = ["solo_modello_etf", "solo_modello_senza_filtro", "solo_modello_forza"];
const COMPARE_KEYS = [...SOLO_KEYS, "etf_pesi_uguali", "indice_SPY", "indice_VWRL"];
// pesi del modello ETF: un colore fisso per ETF, liquidita' in grigio
const ETF_COLORS = [
  "#257de0",
  "#f47230",
  "#00b894",
  "#f2a600",
  "#ee7fac",
  "#6a4ce2",
  "#8a5a2b",
  "#4d4d4d",
  "#c9a400",
];
const VARIANT_NOTES: Record<string, string> = {
  modello:
    "Ogni mese: punteggio di ogni ETF (andamento a 12 mesi escluso l'ultimo, sconto sulla media a 3 anni, volatilita' a 1 anno, stesso peso), i 3 migliori pesati per avere lo stesso rischio (massimo 60% l'uno); un ETF sotto la sua media a 10 mesi non si compra e la sua quota resta in liquidita'.",
  modello_senza_filtro:
    "Come il modello ETF (punteggio, 3 migliori, stesso rischio, massimo 60%) ma senza filtro di tendenza: sempre tutto investito.",
  modello_forza:
    "Forza relativa: ogni mese i 2 ETF con l'andamento a 12 mesi (escluso l'ultimo) piu' alto, a pesi uguali, sempre tutto investito.",
};
const GRAY: Style = { color: "#8a8a8a", width: 2 };

function signed(x: number | null | undefined, d = 1): string {
  if (x === null || x === undefined) return "n.d.";
  return `${x > 0 ? "+" : ""}${pct(x, d)}`;
}

function halves(r: SimResult | undefined): string {
  const h = r?.half_returns;
  if (!h || h.length < 2) return "n.d.";
  return `${signed(h[0])} / ${signed(h[1])}`;
}

function styleOf(r: SimResult): Style {
  if (r.buy_signal && r.exit_rule) return RULE_STYLE[r.exit_rule] ?? GRAY;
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
  core,
  modes,
  etfs,
  weights,
  variantWeights,
  cashRate,
}: {
  results: SimResult[];
  capital: number;
  best?: string | null;
  signalLabels: Record<string, string>;
  ruleLabels?: Record<string, string>;
  core?: string | null;
  modes?: Record<string, string>;
  etfs?: Record<string, string>;
  weights?: { data: string; pesi: Record<string, number>; nota: string | null }[];
  variantWeights?: Record<string, { data: string; pesi: Record<string, number>; nota: string | null }[]>;
  cashRate?: string | null;
}) {
  const withRules = results.some((r) => r.exit_rule);
  const signals = [...new Set(results.map((r) => r.buy_signal).filter((x): x is string => !!x))];
  const [sel, setSel] = useState<string>(best && signals.includes(best) ? best : (signals[0] ?? ""));
  const modeKeys = modes ? Object.keys(modes) : core ? ["liquidita", core] : ["liquidita"];
  const [mode, setMode] = useState<string>(
    modeKeys.includes("modello") ? "modello" : core && modeKeys.includes(core) ? core : "liquidita",
  );
  if (!results.length) return null;

  const idle = mode === "liquidita" ? null : mode;
  const isModel = !!idle && idle.startsWith("modello");
  // il modello ETF da solo: quello della modalita' scelta (il modello base nelle altre)
  const soloShown = (r: SimResult) =>
    !SOLO_KEYS.includes(r.key) || (r.core ?? "modello") === (isModel ? idle : "modello");
  const variant = results.filter((r) => (!r.buy_signal && soloShown(r)) || (r.buy_signal && (r.core ?? null) === idle));
  const compare = COMPARE_KEYS.map((k) => results.find((r) => r.key === k)).filter(
    (r): r is SimResult => !!r,
  );
  const shownWeights = isModel ? (variantWeights?.[idle] ?? (idle === "modello" ? weights : undefined)) : weights;
  const shown = withRules ? variant.filter((r) => !r.buy_signal || r.buy_signal === sel) : results;
  const charted = withRules ? shown.filter((r) => r.buy_signal || CHART_REFS.has(r.key)) : shown;
  const name = (r: SimResult) =>
    r.buy_signal && r.exit_rule && ruleLabels?.[r.exit_rule] ? ruleLabels[r.exit_rule] : r.label;
  const data: Data[] = charted.map((r) => {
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
  const cell = (s: string, rule: string) => variant.find((r) => r.buy_signal === s && r.exit_rule === rule);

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
          {modeKeys.length > 1 ? (
            <>
              {" "}
              Soldi non usati{" "}
              <select value={mode} onChange={(e) => setMode(e.target.value)}>
                {modeKeys.map((k) => (
                  <option key={k} value={k}>
                    {modes?.[k] ?? (k === "liquidita" ? "fermi in liquidita'" : `sempre nell'ETF ${k}`)}
                  </option>
                ))}
              </select>
            </>
          ) : null}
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
            <th
              style={{ textAlign: "right" }}
              title="Rendimento annualizzato nella prima e nella seconda meta' del periodo: una regola che tiene deve andare bene in entrambe"
            >
              Prima / seconda meta'
            </th>
            {withRules ? (
              <th style={{ textAlign: "right" }} title="Mesi medi tra acquisto e vendita (aperti: fino alla fine)">
                Possesso medio
              </th>
            ) : null}
            <th style={{ textAlign: "right" }}>Costi</th>
            <th style={{ textAlign: "right" }} title="Quota media del portafoglio non usata dai segnali">
              {idle ? "Media non nei titoli" : "Liquidita' media"}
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
              <td style={{ textAlign: "right" }}>{halves(r)}</td>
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

      {compare.some((r) => SOLO_KEYS.includes(r.key)) ? (
        <>
          <h4>Confronto dei modelli per i soldi non usati (senza titoli)</h4>
          <table className="small">
            <thead>
              <tr>
                <th>Solo ETF</th>
                <th style={{ textAlign: "right" }}>Rendimento annualizzato</th>
                <th style={{ textAlign: "right" }}>Prima meta'</th>
                <th style={{ textAlign: "right" }}>Seconda meta'</th>
                <th style={{ textAlign: "right" }}>Calo massimo</th>
                <th style={{ textAlign: "right" }}>Operazioni</th>
              </tr>
            </thead>
            <tbody>
              {compare.map((r) => (
                <tr key={r.key}>
                  <td>{r.label}</td>
                  <td style={{ textAlign: "right" }}>{signed(r.annual_return)}</td>
                  <td style={{ textAlign: "right" }}>{signed(r.half_returns?.[0])}</td>
                  <td style={{ textAlign: "right" }}>{signed(r.half_returns?.[1])}</td>
                  <td style={{ textAlign: "right" }}>{pct(r.max_drawdown, 1)}</td>
                  <td style={{ textAlign: "right" }}>{num(r.trades, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small muted">
            Le tre varianti sono fissate prima di guardare i risultati. Si sceglie quella che tiene in entrambe le
            meta&apos; del periodo, non quella che vince di piu&apos;: scegliere la migliore a posteriori vorrebbe dire
            usare il futuro.
          </p>
        </>
      ) : null}

      {shownWeights?.length && etfs ? (
        <ModelWeights
          weights={shownWeights}
          etfs={etfs}
          title={modes?.[isModel ? idle : "modello"] ?? "nel modello ETF"}
          note={VARIANT_NOTES[isModel ? idle : "modello"] ?? VARIANT_NOTES.modello}
        />
      ) : null}

      <p className="small muted">
        Ogni combinazione parte con {amount(capital, "EUR")}
        {isModel
          ? ` ${modes?.[idle] ?? "nel modello ETF"} (pesi qui sotto): per comprare un titolo vende ETF in proporzione, i soldi delle vendite tornano negli ETF al ribilanciamento.`
          : idle
            ? ` investiti nell'ETF ${idle}: per comprare un titolo vende ETF, i soldi delle vendite tornano nell'ETF al ribilanciamento.`
            : " in liquidita'."}{" "}
        {cashRate ? `La liquidita' rende il ${cashRate}. ` : "La liquidita' non rende nulla. "}
        Gli ETF si ribilanciano solo se un peso si sposta di oltre 5 punti.{" "}
        A ogni fine mese compra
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

function ModelWeights({
  weights,
  etfs,
  title,
  note,
}: {
  weights: { data: string; pesi: Record<string, number>; nota: string | null }[];
  etfs: Record<string, string>;
  title: string;
  note: string;
}) {
  const ids = Object.keys(etfs);
  const x = weights.map((w) => w.data);
  const data: Data[] = [
    ...ids.map(
      (id, k): Data => ({
        type: "scatter",
        mode: "lines",
        stackgroup: "w",
        name: `${id} · ${etfs[id]}`,
        x,
        y: weights.map((w) => (w.pesi[id] ?? 0) * 100),
        line: { color: ETF_COLORS[k % ETF_COLORS.length], width: 0.5, shape: "hv" },
        hovertemplate: `${id}: %{y:.0f}%<extra></extra>`,
      }),
    ),
    {
      type: "scatter",
      mode: "lines",
      stackgroup: "w",
      name: "Liquidita' (filtro di tendenza)",
      x,
      y: weights.map((w) => Math.max(0, 100 - Object.values(w.pesi).reduce((a, b) => a + b, 0) * 100)),
      line: { color: "#d6d6d2", width: 0.5, shape: "hv" },
      hovertemplate: "Liquidita': %{y:.0f}%<extra></extra>",
    },
  ];
  return (
    <>
      <h4>Pesi nel tempo: soldi non usati {title}</h4>
      <Chart
        data={data}
        layout={{
          height: 260,
          margin: { l: 56, r: 16, t: 8, b: 40 },
          xaxis: { ...AXIS },
          yaxis: { ...AXIS, ticksuffix: "%", range: [0, 100] },
          legend: { orientation: "h", y: -0.2 },
          hovermode: "x unified",
        }}
      />
      <p className="small muted">
        {note} Solo prezzi noti a ogni data, regole fissate prima di guardare i risultati.
      </p>
    </>
  );
}

