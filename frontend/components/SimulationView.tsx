"use client";

import type { Data } from "plotly.js";
import { useState } from "react";
import { AXIS } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import type { OutcomeDistribution, OutOfSample, SimResult, TrialReport } from "@/lib/api";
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
const CHART_REFS = new Set(["indice_SPY", "indice_VWRL"]);
// le varianti del modello ETF da sole (senza titoli), confrontate in una tabella a parte
const SOLO_KEYS = ["solo_modello_etf", "solo_modello_senza_filtro", "solo_modello_forza"];
// righe della sezione ETF che non sono strategie con i titoli
const isEtfRow = (r: SimResult) => SOLO_KEYS.includes(r.key) || r.key.startsWith("etf_");
// strategie alternative a pesi (ADR 0033), nella loro sezione
const isStrategyRow = (r: SimResult) => r.key.startsWith("strategia_");
const STRATEGY_COLORS: Record<string, string> = {
  strategia_momentum: "#257de0",
  strategia_qualita_momentum: "#00b894",
  strategia_rotazione_etf: "#f47230",
  strategia_nucleo_momentum: "#7fb3f0",
  strategia_nucleo_qualita_momentum: "#7fd9c3",
  strategia_nucleo_rotazione_etf: "#f7ae84",
  strategia_multifattore: "#c2185b",
  strategia_nucleo_multifattore: "#ee7fac",
};
const STRATEGY_NOTES =
  "Regole fissate prima di guardare i risultati. Momentum: a fine marzo, giugno, settembre e dicembre i 20 titoli che a quella data erano nell'S&P 500 con l'andamento piu' alto da 12 mesi fa a 1 mese fa, a pesi uguali. Qualita' + momentum: lo stesso, ma solo fra i titoli con il punteggio di qualita' della scheda nella meta' alta. Rotazione fra gli ETF: ogni mese i 3 ETF piu' forti (stesso andamento), a pesi uguali; uno con rendimento a 12 mesi negativo lascia la sua quota ai titoli di Stato USA (IEF). Multifattore: a fine trimestre i 40 titoli con la media piu' alta di tre punteggi relativi (qualita' della scheda, valore = utili e free cash flow rispetto al prezzo, momentum come sopra), a pesi uguali. Nucleo: 70% S&P 500 sempre, 30% nella strategia. Finche' una strategia non puo' scegliere i soldi restano nell'S&P 500. Si ribilancia solo se un peso si sposta di oltre 1 punto; stesse commissioni delle altre simulazioni.";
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

function merit(trials: TrialReport | null | undefined, key: string): string {
  const t = trials?.per_combinazione[key];
  return t ? pct(t.probabilita, 0) : "-";
}

function TrialNote({ trials }: { trials?: TrialReport | null }) {
  if (!trials) return null;
  const best = trials.per_combinazione[trials.migliore];
  return (
    <div className="notice small">
      <strong>Contatore delle prove:</strong> finora {trials.prove_totali} combinazioni provate (
      {trials.prove_in_questa_taratura} in questa taratura). Con tante prove qualcuna batte l&apos;S&amp;P 500 per
      fortuna: la colonna &quot;Batte l&apos;indice per merito&quot; corregge per questo. La migliore contro
      l&apos;indice ({trials.migliore}) ha probabilita&apos; {pct(best.probabilita, 0)} (senza correzione{" "}
      {pct(best.probabilita_senza_correzione, 0)}):{" "}
      {trials.migliore_regge
        ? "il vantaggio regge alla correzione."
        : "il vantaggio non basta a escludere la fortuna (serve almeno il 95%)."}
    </div>
  );
}

function OutOfSampleView({ o, names }: { o?: OutOfSample | null; names: Record<string, string> }) {
  if (!o) return null;
  const rho = o.correlazione_di_rango;
  return (
    <div className="card">
      <h3>Prova su dati mai visti</h3>
      <p className="small muted">
        Si sceglie la combinazione migliore guardando solo {o.periodo_scelta[0]} - {o.periodo_scelta[1]} e la si
        giudica su {o.periodo_giudizio[0]} - {o.periodo_giudizio[1]}, che nella scelta non ha pesato. Rendimenti
        annualizzati.
      </p>
      <p>
        La scelta, <strong>{names[o.scelta] ?? o.scelta}</strong>, nel periodo di giudizio fa {signed(o.scelta_seconda_meta)}{" "}
        l&apos;anno contro {signed(o.indice_seconda_meta)} dell&apos;S&amp;P 500:{" "}
        {o.scelta_batte_indice ? "lo batte" : "non lo batte"} ed e&apos; al posto {o.scelta_posto} su {o.combinazioni}.
        Delle prime cinque, {o.prime_cinque_battono_indice} battono l&apos;indice.
        {rho == null
          ? ""
          : ` Correlazione di rango tra i due periodi ${num(rho, 2)}: ${
              rho > 0.5 ? "la classifica tende a ripetersi" : rho > 0.2 ? "si ripete poco" : "quasi non si ripete (molta fortuna)"
            }.`}
      </p>
      <table className="small">
        <thead>
          <tr>
            <th>Prime cinque nel periodo di scelta</th>
            <th style={{ textAlign: "right" }}>Periodo di scelta</th>
            <th style={{ textAlign: "right" }}>Periodo di giudizio</th>
            <th style={{ textAlign: "right" }}>Posto nel giudizio</th>
            <th>Batte l&apos;indice nel giudizio</th>
          </tr>
        </thead>
        <tbody>
          {o.prime_cinque.map((t) => (
            <tr key={t.chiave}>
              <td>{names[t.chiave] ?? t.chiave}</td>
              <td style={{ textAlign: "right" }}>{signed(t.prima_meta)}</td>
              <td style={{ textAlign: "right" }}>{signed(t.seconda_meta)}</td>
              <td style={{ textAlign: "right" }}>
                {t.posto_seconda_meta} su {o.combinazioni}
              </td>
              <td>{t.batte_indice_seconda_meta ? "si'" : "no"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DistributionView({ d, names }: { d?: OutcomeDistribution | null; names: Record<string, string> }) {
  if (!d) return null;
  const range = (x: { p5: number; p50: number; p95: number }) => `${signed(x.p5)} / ${signed(x.p50)} / ${signed(x.p95)}`;
  return (
    <div className="card">
      <h3>Distribuzione dei risultati possibili</h3>
      <p className="small muted">
        I mesi della storia rimescolati {num(d.percorsi, 0)} volte a blocchi di {d.blocco_mesi} mesi, gli stessi mesi
        per la combinazione e per l&apos;S&amp;P 500. Mostra quanto il risultato dipende dall&apos;ordine in cui sono
        arrivati gli anni buoni e cattivi, e quanto spesso si resta {d.finestra_mesi / 12} anni di fila sotto
        l&apos;indice: e&apos; il momento in cui si abbandona una strategia.
      </p>
      <table className="small">
        <thead>
          <tr>
            <th>Combinazione</th>
            <th style={{ textAlign: "right" }}>Rendimento annuo (5% / mediana / 95%)</th>
            <th style={{ textAlign: "right" }}>Vantaggio sull&apos;indice (5% / mediana / 95%)</th>
            <th style={{ textAlign: "right" }}>Finisce sotto l&apos;indice</th>
            <th style={{ textAlign: "right" }}>Almeno 3 anni di fila sotto</th>
            <th style={{ textAlign: "right" }}>Nella storia vera: finestre di 3 anni sotto</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(d.per_combinazione).map(([k, r]) => (
            <tr key={k}>
              <td>{names[k] ?? k}</td>
              <td style={{ textAlign: "right" }}>{range(r.rendimento_annuo)}</td>
              <td style={{ textAlign: "right" }}>{range(r.vantaggio_annuo)}</td>
              <td style={{ textAlign: "right" }}>{pct(r.prob_sotto_indice_alla_fine, 0)}</td>
              <td style={{ textAlign: "right" }}>{pct(r.prob_tre_anni_sotto_indice, 0)}</td>
              <td style={{ textAlign: "right" }}>{pct(r.storia_finestre_tre_anni_sotto, 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function taxTotal(r: SimResult): string {
  if (r.taxes_eur == null) return "-";
  return amount((r.taxes_eur ?? 0) + (r.stamp_eur ?? 0) + (r.exit_tax_eur ?? 0), "EUR");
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
  taxNote,
  trials,
  outOfSample,
  distribution,
  strategies,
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
  taxNote?: string | null;
  trials?: TrialReport | null;
  outOfSample?: OutOfSample | null;
  distribution?: OutcomeDistribution | null;
  strategies?: { etichette: Record<string, string>; ultimi_pesi: Record<string, { data: string; pesi: Record<string, number> }> };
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
  // gli ETF da soli stanno nella loro sezione, qui solo strategie con i titoli e indici
  const variant = results.filter(
    (r) => (!r.buy_signal && !isEtfRow(r) && !isStrategyRow(r)) || (r.buy_signal && (r.core ?? null) === idle),
  );
  const etfRows = results.filter(isEtfRow);
  const strategyRows = results.filter(isStrategyRow);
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
      <TimeChart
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
            <th
              style={{ textAlign: "right" }}
              title="Probabilita' che batta l'S&P 500 per merito e non per fortuna, tenendo conto di tutte le combinazioni provate (Sharpe sgonfiato)"
            >
              Batte l&apos;indice per merito
            </th>
            <th style={{ textAlign: "right" }} title="Imposte pagate sulle vendite, bollo e imposta se si vendesse tutto alla fine (gia' tolte dal valore)">
              Imposte e bollo
            </th>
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
              <td style={{ textAlign: "right" }}>{merit(trials, r.key)}</td>
              <td style={{ textAlign: "right" }}>{taxTotal(r)}</td>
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
        Ogni combinazione parte con {amount(capital, "EUR")}
        {isModel
          ? ` ${modes?.[idle] ?? "nel modello ETF"} (sezione ETF qui sotto): per comprare un titolo vende ETF in proporzione, i soldi delle vendite tornano negli ETF al ribilanciamento.`
          : idle
            ? ` investiti nell'ETF ${idle}: per comprare un titolo vende ETF, i soldi delle vendite tornano nell'ETF al ribilanciamento.`
            : " in liquidita'."}{" "}
        {cashRate ? `La liquidita' rende il ${cashRate}. ` : "La liquidita' non rende nulla. "}
        {taxNote ? `${taxNote} ` : "Valori al lordo delle imposte. "}
        Gli ETF si ribilanciano solo se un peso si sposta di oltre 5 punti.{" "}
        A ogni fine mese compra
        il 2,5% del portafoglio per ogni titolo con il segnale attivo, fino al 10% per titolo, alla seduta successiva.
        {withRules
          ? " Vende con una delle quattro regole: dopo 12 mesi; quando il segnale si spegne, con un margine (DCF: prezzo sopra il valore Base; storia: tornato nella meta' bassa della sua storia; ciclo: oltre circa 25 volte gli utili medi; qualita' e andamento: andamento negativo o sotto la media a 200 giorni); quando il prezzo supera il valore Bull; oppure a -25% dal massimo raggiunto dopo l'acquisto."
          : " Rivende ogni acquisto dopo 12 mesi."}{" "}
        Commissione 0,10% con minimo 2,50 € per ordine, cambio BCE, dividendi reinvestiti{taxNote ? "" : ", niente tasse"}. Gli indici di
        riferimento (S&P 500 e FTSE All-World, tramite i loro ETF a rendimento totale) e la watchlist a pesi uguali sono
        comprati all'inizio e tenuti. Titoli di oggi, quindi senza quelli usciti dal listino: il passato e' piu'
        favorevole del vero. Non e' una promessa di rendimento e non e' consulenza finanziaria.
      </p>
      <TrialNote trials={trials} />
      <OutOfSampleView o={outOfSample} names={Object.fromEntries(results.map((r) => [r.key, r.label]))} />
      <DistributionView d={distribution} names={Object.fromEntries(results.map((r) => [r.key, r.label]))} />

      {strategyRows.length ? (
        <StrategySection
          rows={strategyRows}
          refs={results.filter(
            (r) => CHART_REFS.has(r.key) || r.key === "pesi_uguali" || r.key.startsWith("classico_"),
          )}
          capital={capital}
          last={strategies?.ultimi_pesi}
          trials={trials}
        />
      ) : null}

      {etfRows.length ? (
        <EtfSection
          rows={etfRows}
          refs={results.filter((r) => CHART_REFS.has(r.key))}
          capital={capital}
          modes={modes}
          initial={isModel ? idle : "modello"}
          etfs={etfs}
          weights={weights}
          variantWeights={variantWeights}
        />
      ) : null}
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
      <TimeChart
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


const ETF_LINE_COLORS: Record<string, string> = {
  solo_modello_etf: "#008a17",
  solo_modello_senza_filtro: "#257de0",
  solo_modello_forza: "#f47230",
  etf_pesi_uguali: "#8a8a8a",
};

function EtfSection({
  rows,
  refs,
  capital,
  modes,
  initial,
  etfs,
  weights,
  variantWeights,
}: {
  rows: SimResult[];
  refs: SimResult[];
  capital: number;
  modes?: Record<string, string>;
  initial: string;
  etfs?: Record<string, string>;
  weights?: { data: string; pesi: Record<string, number>; nota: string | null }[];
  variantWeights?: Record<string, { data: string; pesi: Record<string, number>; nota: string | null }[]>;
}) {
  const variants = Object.keys(variantWeights ?? {}).length ? Object.keys(variantWeights ?? {}) : ["modello"];
  const [v, setV] = useState<string>(variants.includes(initial) ? initial : variants[0]);
  const models = SOLO_KEYS.map((k) => rows.find((r) => r.key === k)).filter((r): r is SimResult => !!r);
  const eq = rows.find((r) => r.key === "etf_pesi_uguali");
  // ogni ETF comprato e tenuto (quelli gia' fra gli indici di riferimento non si ripetono)
  const singles = rows.filter(
    (r) =>
      r.key.startsWith("etf_") &&
      r.key !== "etf_pesi_uguali" &&
      !refs.some((x) => x.key === `indice_${r.key.slice(4)}`),
  );
  const charted = [...models, ...(eq ? [eq] : []), ...refs];
  const data: Data[] = charted.map((r) => {
    const st = REF_STYLE[r.key] ?? GRAY;
    const color = ETF_LINE_COLORS[r.key] ?? st.color;
    const dash = SOLO_KEYS.includes(r.key) ? undefined : st.dash;
    return {
      type: "scatter",
      mode: "lines",
      name: `${r.label} (${signed(r.annual_return)} l'anno)`,
      x: r.points.map((p) => p.as_of),
      y: r.points.map((p) => p.value),
      line: { color, width: 2, dash },
      hovertemplate: `${r.label}<br>%{x|%b %Y}: %{y:,.0f} €<extra></extra>`,
    };
  });
  const row = (r: SimResult, bold = false) => (
    <tr key={r.key} style={bold ? { fontWeight: 650 } : undefined}>
      <td>{r.label}</td>
      <td style={{ textAlign: "right" }}>{amount(r.end_value, "EUR")}</td>
      <td style={{ textAlign: "right" }}>{signed(r.annual_return)}</td>
      <td style={{ textAlign: "right" }}>{signed(r.half_returns?.[0])}</td>
      <td style={{ textAlign: "right" }}>{signed(r.half_returns?.[1])}</td>
      <td style={{ textAlign: "right" }}>{pct(r.max_drawdown, 1)}</td>
      <td style={{ textAlign: "right" }}>{num(r.trades + (r.core_switches ?? 0), 0)}</td>
    </tr>
  );
  const shownWeights = variantWeights?.[v] ?? (v === "modello" ? weights : undefined);
  return (
    <>
      <h3>ETF per i soldi non usati: {amount(capital, "EUR")} solo in ETF</h3>
      <p className="small muted">
        Qui gli ETF da soli, senza titoli: le tre strategie di scelta fra gli ETF, ogni ETF comprato all&apos;inizio e
        tenuto, e gli indici di riferimento.
      </p>
      <TimeChart
        data={data}
        layout={{
          height: 340,
          margin: { l: 84, r: 16, t: 16, b: 44 },
          xaxis: { ...AXIS },
          yaxis: { ...AXIS, title: { text: "Valore (€)" }, tickformat: ",.0f" },
          legend: { orientation: "h", y: -0.15 },
          hovermode: "x unified",
        }}
      />
      <table className="small">
        <thead>
          <tr>
            <th>Solo ETF</th>
            <th style={{ textAlign: "right" }}>Valore finale</th>
            <th style={{ textAlign: "right" }}>Rendimento annualizzato</th>
            <th style={{ textAlign: "right" }}>Prima meta&apos;</th>
            <th style={{ textAlign: "right" }}>Seconda meta&apos;</th>
            <th style={{ textAlign: "right" }}>Calo massimo</th>
            <th style={{ textAlign: "right" }}>Operazioni</th>
          </tr>
        </thead>
        <tbody>
          {models.map((r) => row(r, true))}
          {eq ? row(eq) : null}
          {refs.map((r) => row(r))}
          {singles.length ? (
            <tr>
              <td colSpan={7} className="muted">
                Ogni ETF comprato e tenuto
              </td>
            </tr>
          ) : null}
          {singles.map((r) => row(r))}
        </tbody>
      </table>
      <p className="small muted">
        Le tre strategie sono fissate prima di guardare i risultati. Si sceglie quella che tiene in entrambe le
        meta&apos; del periodo, non quella che vince di piu&apos;: scegliere la migliore a posteriori vorrebbe dire
        usare il futuro.
      </p>
      {shownWeights?.length && etfs ? (
        <>
          {variants.length > 1 ? (
            <label>
              Pesi nel tempo{" "}
              <select value={v} onChange={(e) => setV(e.target.value)}>
                {variants.map((k) => (
                  <option key={k} value={k}>
                    {modes?.[k] ?? k}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <ModelWeights
            weights={shownWeights}
            etfs={etfs}
            title={modes?.[v] ?? "nel modello ETF"}
            note={VARIANT_NOTES[v] ?? VARIANT_NOTES.modello}
          />
        </>
      ) : null}
    </>
  );
}

function StrategySection({
  rows,
  refs,
  capital,
  last,
  trials,
}: {
  rows: SimResult[];
  refs: SimResult[];
  capital: number;
  last?: Record<string, { data: string; pesi: Record<string, number> }>;
  trials?: TrialReport | null;
}) {
  const spy = refs.find((r) => r.key === "indice_SPY");
  const beats = (r: SimResult) => {
    const a = r.half_returns ?? [];
    const b = spy?.half_returns ?? [];
    return a.length === 2 && b.length === 2 && a.every((h, i) => h !== null && b[i] !== null && h > (b[i] as number));
  };
  const data: Data[] = [...rows, ...refs.filter((r) => CHART_REFS.has(r.key))].map((r) => {
    const st = REF_STYLE[r.key];
    return {
      type: "scatter",
      mode: "lines",
      name: `${r.label} (${signed(r.annual_return)} l'anno)`,
      x: r.points.map((p) => p.as_of),
      y: r.points.map((p) => p.value),
      line: { color: STRATEGY_COLORS[r.key] ?? st?.color ?? GRAY.color, width: 2, dash: st?.dash },
      hovertemplate: `${r.label}<br>%{x|%b %Y}: %{y:,.0f} €<extra></extra>`,
    };
  });
  return (
    <>
      <h3>Strategie alternative: {amount(capital, "EUR")} senza i segnali di acquisto</h3>
      <p className="small muted">{STRATEGY_NOTES}</p>
      <TimeChart
        data={data}
        layout={{
          height: 360,
          margin: { l: 84, r: 16, t: 16, b: 44 },
          xaxis: { ...AXIS },
          yaxis: { ...AXIS, title: { text: "Valore (€)" }, tickformat: ",.0f" },
          legend: { orientation: "h", y: -0.15 },
          hovermode: "x unified",
        }}
      />
      <table className="small">
        <thead>
          <tr>
            <th>Strategia</th>
            <th style={{ textAlign: "right" }}>Valore finale</th>
            <th style={{ textAlign: "right" }}>Rendimento annualizzato</th>
            <th style={{ textAlign: "right" }}>Prima meta&apos;</th>
            <th style={{ textAlign: "right" }}>Seconda meta&apos;</th>
            <th style={{ textAlign: "right" }}>Calo massimo</th>
            <th style={{ textAlign: "right" }}>Operazioni</th>
            <th style={{ textAlign: "right" }}>Costi</th>
            <th
              style={{ textAlign: "right" }}
              title="Probabilita' che batta l'S&P 500 per merito e non per fortuna, tenendo conto di tutte le combinazioni provate (Sharpe sgonfiato)"
            >
              Batte l&apos;indice per merito
            </th>
            <th style={{ textAlign: "right" }} title="Imposte pagate sulle vendite, bollo e imposta se si vendesse tutto alla fine (gia' tolte dal valore)">
              Imposte e bollo
            </th>
            <th>Batte l&apos;S&amp;P 500 in entrambe le meta&apos;</th>
          </tr>
        </thead>
        <tbody>
          {[...rows, ...refs].map((r) => (
            <tr key={r.key} style={beats(r) ? { fontWeight: 650 } : undefined}>
              <td>{r.label}</td>
              <td style={{ textAlign: "right" }}>{amount(r.end_value, "EUR")}</td>
              <td style={{ textAlign: "right" }}>{signed(r.annual_return)}</td>
              <td style={{ textAlign: "right" }}>{signed(r.half_returns?.[0])}</td>
              <td style={{ textAlign: "right" }}>{signed(r.half_returns?.[1])}</td>
              <td style={{ textAlign: "right" }}>{pct(r.max_drawdown, 1)}</td>
              <td style={{ textAlign: "right" }}>{num(r.trades + (r.core_switches ?? 0), 0)}</td>
              <td style={{ textAlign: "right" }}>{amount(r.costs_eur, "EUR")}</td>
              <td style={{ textAlign: "right" }}>{merit(trials, r.key)}</td>
              <td style={{ textAlign: "right" }}>{taxTotal(r)}</td>
              <td>{isStrategyRow(r) ? (beats(r) ? "si'" : "no") : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {last ? (
        <details>
          <summary className="small">Cosa terrebbe ogni strategia all&apos;ultima scelta</summary>
          <ul className="small">
            {rows.map((r) => {
              const w = last[r.key.replace("strategia_", "")];
              if (!w) return null;
              const parts = Object.entries(w.pesi)
                .sort((a, b) => b[1] - a[1])
                .map(([k, v]) => `${k} ${pct(v, 0)}`);
              return (
                <li key={r.key}>
                  {r.label} ({w.data}): {parts.join(", ")}
                </li>
              );
            })}
          </ul>
        </details>
      ) : null}
      <p className="small muted">
        Una strategia e&apos; promossa solo se batte l&apos;S&amp;P 500 sia nella prima sia nella seconda meta&apos; del
        periodo: vincere solo sul totale puo&apos; essere fortuna. Rigiocare il passato non promette rendimenti futuri e
        non e&apos; consulenza finanziaria.
      </p>
    </>
  );
}
