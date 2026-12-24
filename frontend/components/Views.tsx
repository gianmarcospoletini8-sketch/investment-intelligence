"use client";

import type { Data } from "plotly.js";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import { Warnings } from "@/components/bits";
import type { ChartNote, Comparables, Fundamentals, Prices } from "@/lib/api";
import { money, multiple, num, pct } from "@/lib/format";

/** Posizione di una nota sul grafico: il suo prezzo, oppure la chiusura dell'ultimo giorno
 * di borsa fino alla sua data. Fuori dal periodo mostrato = non si disegna. */
function notePoint(p: Prices, n: ChartNote): [string, number] | null {
  if (!p.dates.length || n.data < p.dates[0] || n.data > p.dates[p.dates.length - 1]) return null;
  let k = 0;
  for (let i = 0; i < p.dates.length && p.dates[i] <= n.data; i++) k = i;
  const y = n.prezzo ?? p.close[k];
  return y == null ? null : [p.dates[k], y];
}

export function PriceChart({ p, notes = [] }: { p: Prices; notes?: ChartNote[] }) {
  if (!p.dates.length) {
    return (
      <div className="notice">
        Nessun prezzo validato per {p.instrument}. Gli aggiornamenti notturni lo scaricano se il titolo e' nella
        watchlist.
      </div>
    );
  }
  return (
    <>
      <Chart
        data={[
          {
            type: "scatter",
            mode: "lines",
            x: p.dates,
            y: p.close,
            line: { color: SERIES_1, width: 2 },
            hovertemplate: `%{x|%d/%m/%Y}: %{y:,.2f} ${p.currency ?? ""}<extra></extra>`,
            name: "Chiusura",
          } as Data,
          ...noteTrace(p, notes),
        ]}
        layout={{
          height: 300,
          hovermode: "x unified",
          xaxis: { ...AXIS, type: "date", showspikes: true, spikemode: "across", spikethickness: 1, spikecolor: "#999" },
          yaxis: { ...AXIS, title: { text: p.currency ?? "" } },
          showlegend: false,
        }}
      />
      <p className="small muted">
        Fonte {p.source} ({adjustmentText(p)}), ultimo dato {p.last_date}. Fonti disponibili:{" "}
        {p.available_sources.join(", ")}.
      </p>
      <Warnings items={p.warnings} title="Avvisi sui prezzi" />
    </>
  );
}

function adjustmentText(p: Prices): string {
  if (p.adjustment === "split_dividend") return "prezzi rettificati per frazionamenti e dividendi";
  if (p.adjustment === "split") return "prezzi rettificati per i frazionamenti, dividendi esclusi";
  if (p.adjustment !== "raw" || p.warnings.length) return `rettifica: ${p.adjustment}`;
  if (!p.split_applied.length) return "prezzi di borsa, nessun frazionamento, dividendi esclusi";
  const list = p.split_applied.map((s) => `${num(s.rapporto, 2).replace(/,00$/, "")} per 1 del ${s.data}`);
  return `prezzi riportati alla scala di oggi per i frazionamenti: ${list.join(", ")}; dividendi esclusi`;
}

function noteTrace(p: Prices, notes: ChartNote[]): Data[] {
  const pts = notes.map((n) => [n, notePoint(p, n)] as const).filter(([, pt]) => pt !== null);
  if (!pts.length) return [];
  return [
    {
      type: "scatter",
      mode: "markers",
      x: pts.map(([, pt]) => pt![0]),
      y: pts.map(([, pt]) => pt![1]),
      text: pts.map(([n]) => n.testo),
      marker: { symbol: "diamond", size: 10, color: "#c2410c", line: { color: "#fff", width: 1 } },
      hovertemplate: "Nota: %{text}<extra></extra>",
      name: "Le tue note",
    } as Data,
  ];
}

const RATIO_LABEL: Record<string, string> = {
  revenue_growth: "Crescita dei ricavi",
  eps_growth: "Crescita dell'utile per azione",
  gross_margin: "Margine lordo",
  operating_margin: "Margine operativo",
  ebitda_margin: "Margine EBITDA",
  net_margin: "Margine netto",
  fcf_margin: "Margine free cash flow",
  fcf_after_sbc_margin: "Margine FCF al netto delle stock option",
  sbc_to_revenue: "Stock option ai dipendenti / ricavi",
  roe: "ROE",
  roa: "ROA",
  roic: "ROIC",
  asset_turnover: "Rotazione dell'attivo",
  current_ratio: "Indice di liquidita'",
  debt_to_equity: "Debito / patrimonio",
  net_debt_to_ebitda: "Debito netto / EBITDA",
  interest_coverage: "Copertura degli interessi",
  payout_ratio: "Payout",
  effective_tax_rate: "Aliquota effettiva",
};
const RATIO_NOT_PERCENT = new Set(["current_ratio", "debt_to_equity", "net_debt_to_ebitda", "interest_coverage", "asset_turnover"]);

export function FundamentalsView({ f }: { f: Fundamentals }) {
  const years = [...new Set(f.indici.map((r) => r.fiscal_year_end))].sort().slice(-5);
  const names = [...new Set(f.indici.map((r) => r.name))];
  const get = (n: string, y: string) => f.indici.find((r) => r.name === n && r.fiscal_year_end === y);
  if (!years.length) return <div className="notice">Nessun bilancio annuale noto per questo emittente alla data.</div>;
  return (
    <>
      <div style={{ overflowX: "auto" }}>
        <table className="small">
          <thead>
            <tr>
              <th>Indice (esercizio chiuso il)</th>
              {years.map((y) => (
                <th key={y} className="num">
                  {y}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {names.map((n) => (
              <tr key={n}>
                <td title={get(n, years.at(-1)!)?.formula}>{RATIO_LABEL[n] ?? n}</td>
                {years.map((y) => {
                  const r = get(n, y);
                  const v = r?.value === null || r?.value === undefined ? null : Number(r.value);
                  return (
                    <td key={y} className="num" title={r?.reason ?? r?.formula}>
                      {v === null ? <span className="muted">n.d.</span> : RATIO_NOT_PERCENT.has(n) ? num(v, 2) : pct(v)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        Bilanci ufficiali (SEC EDGAR o ESEF), in {f.bilanci.currency}. Passa il mouse su un indice per la formula, su
        &quot;n.d.&quot; per il motivo.
      </p>
      <Warnings items={f.bilanci.warnings} title="Avvisi sui bilanci" />
      {f.stabilita ? <StabilityTable s={f.stabilita} /> : null}
      {f.allocazione ? <AllocationCard a={f.allocazione} /> : null}
      {f.scadenze_debito ? <DebtCard d={f.scadenze_debito} /> : null}
    </>
  );
}

const GRADE_COLOR: Record<string, string> = { A: "#2e7d32", B: "#558b2f", C: "#e65100", D: "#c62828" };
const GRADE_NAME: Record<string, string> = {
  reinvestimento: "Rendimento del capitale aggiunto",
  azioni: "Azioni in circolazione",
  finanziamento: "Dividendi e riacquisti pagati con la cassa generata",
};
const USE_NAME: Record<string, string> = {
  investimenti: "Investimenti (capex)",
  acquisizioni: "Acquisizioni",
  dividendi: "Dividendi",
  riacquisti: "Riacquisti di azioni",
};

function bigMoney(x: number | null | undefined, ccy?: string | null): string {
  if (x == null) return "-";
  const c = ccy ?? "";
  if (Math.abs(x) >= 1e9) return `${num(x / 1e9, 1)} mld ${c}`;
  if (Math.abs(x) >= 1e6) return `${num(x / 1e6, 0)} mln ${c}`;
  return `${num(x, 0)} ${c}`;
}

/** Pagella dell'allocazione del capitale (ADR 0070). */
function AllocationCard({ a }: { a: NonNullable<Fundamentals["allocazione"]> }) {
  const g = (v: string) => <strong style={{ color: GRADE_COLOR[v] ?? "#555" }}>{v}</strong>;
  if (a.voto === "n.d." && !a.voti) {
    return (
      <>
        <h3>Allocazione del capitale</h3>
        <p className="muted">Non valutabile: {a.motivo}.</p>
      </>
    );
  }
  return (
    <>
      <h3>Allocazione del capitale</h3>
      <p>
        Voto complessivo {g(a.voto)} sugli esercizi dal {a.dal} al {a.al} ({a.esercizi} anni di flussi).
      </p>
      <table className="small">
        <tbody>
          {Object.entries(a.voti ?? {}).map(([k, v]) => (
            <tr key={k}>
              <td title={a.regole[k]}>{GRADE_NAME[k] ?? k}</td>
              <td>{g(v)}</td>
              <td className="num">
                {k === "reinvestimento"
                  ? a.rendimento_capitale_aggiunto == null
                    ? a.nota_rendimento
                    : pct(a.rendimento_capitale_aggiunto)
                  : k === "azioni"
                    ? a.azioni_variazione_annua == null
                      ? "-"
                      : `${pct(a.azioni_variazione_annua)} l'anno`
                    : a.distribuito_su_flusso_libero == null
                      ? "flusso libero non positivo"
                      : `${pct(a.distribuito_su_flusso_libero, 0)} del flusso libero`}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <table className="small">
        <thead>
          <tr>
            <th>Dove è andata la cassa</th>
            <th className="num">Totale</th>
            <th className="num">Quota</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(a.impieghi ?? {}).map(([k, v]) => (
            <tr key={k}>
              <td>{USE_NAME[k] ?? k}</td>
              <td className="num">{v == null ? "non riportato" : bigMoney(v, a.valuta)}</td>
              <td className="num">{a.quote?.[k] == null ? "-" : pct(a.quote[k], 0)}</td>
            </tr>
          ))}
          <tr>
            <td>Flusso di cassa operativo del periodo</td>
            <td className="num">{bigMoney(a.flusso_operativo, a.valuta)}</td>
            <td />
          </tr>
          <tr>
            <td>Variazione del debito / della cassa</td>
            <td className="num">
              {bigMoney(a.debito_variazione, a.valuta)} / {bigMoney(a.cassa_variazione, a.valuta)}
            </td>
            <td />
          </tr>
        </tbody>
      </table>
      <p className="small muted">Passa il mouse su ogni voce per la regola del voto.</p>
    </>
  );
}

const DEBT_LEVEL: Record<string, { text: string; color: string }> = {
  basso: { text: "basso: le scadenze dei prossimi due anni sono coperte", color: "#2e7d32" },
  medio: { text: "medio: servono circa due anni di flusso libero", color: "#e65100" },
  alto: { text: "alto: le scadenze vicine superano cassa e flusso libero", color: "#c62828" },
  non_valutabile: { text: "non valutabile", color: "#555" },
};

/** Scadenze del debito (ADR 0071). */
function DebtCard({ d }: { d: NonNullable<Fundamentals["scadenze_debito"]> }) {
  const lv = DEBT_LEVEL[d.livello];
  return (
    <>
      <h3>Scadenze del debito</h3>
      <p>
        Rischio di rifinanziamento <strong style={{ color: lv.color }}>{lv.text}</strong>
        {d.livello === "non_valutabile" ? ` (${d.motivo})` : ""}.
      </p>
      {d.scadenze ? (
        <>
          <table className="small">
            <thead>
              <tr>
                <th>Rimborso (esercizio chiuso il {d.esercizio})</th>
                <th className="num">Importo</th>
              </tr>
            </thead>
            <tbody>
              {d.scadenze.map((s) => (
                <tr key={s.quando}>
                  <td>
                    {s.quando}
                    {d.muri?.includes(s.quando) ? <strong style={{ color: "#e65100" }}> (muro)</strong> : null}
                  </td>
                  <td className="num">{s.importo == null ? "non riportato" : bigMoney(s.importo, d.valuta)}</td>
                </tr>
              ))}
              <tr>
                <td>Cassa / flusso di cassa libero dell&apos;ultimo anno</td>
                <td className="num">
                  {bigMoney(d.cassa, d.valuta)} / {bigMoney(d.flusso_libero, d.valuta)}
                </td>
              </tr>
              <tr>
                <td>Costo medio del debito (interessi / debito)</td>
                <td className="num">{d.costo_medio_debito == null ? "-" : pct(d.costo_medio_debito)}</td>
              </tr>
            </tbody>
          </table>
          {d.note?.length ? <p className="small">{d.note.join("; ")}.</p> : null}
        </>
      ) : null}
      <p className="small muted">{d.regole}</p>
    </>
  );
}

const STABILITY_COLOR: Record<string, string> = {
  stabile: "#2e7d32",
  variabile: "#e65100",
  instabile: "#c62828",
  pochi_anni: "#555",
};

/** Stabilita' della redditivita' negli anni (ADR 0068). */
function StabilityTable({ s }: { s: NonNullable<Fundamentals["stabilita"]> }) {
  const pt = (x: number | null) => (x === null ? "-" : `${num(x * 100, 1)} pt`);
  return (
    <>
      <h3>Stabilità della redditività</h3>
      <p>
        Giudizio:{" "}
        <strong style={{ color: STABILITY_COLOR[s.giudizio] ?? "#555" }}>
          {s.giudizio === "pochi_anni" ? "troppo pochi esercizi" : s.giudizio}
        </strong>
        {s.guida ? ` (dal ${RATIO_LABEL[s.guida] ?? s.guida})` : null}.
      </p>
      <div style={{ overflowX: "auto" }}>
        <table className="small">
          <thead>
            <tr>
              <th>Indice</th>
              <th className="num">Esercizi</th>
              <th className="num">Mediana</th>
              <th className="num">Minimo</th>
              <th className="num">Massimo</th>
              <th className="num">Oscillazione</th>
              <th className="num">Tendenza annua</th>
              <th>Giudizio</th>
            </tr>
          </thead>
          <tbody>
            {s.indici.map((r) => (
              <tr key={r.indice}>
                <td>{RATIO_LABEL[r.indice] ?? r.indice}</td>
                <td className="num">{r.anni}</td>
                <td className="num">{r.mediana === null ? "-" : pct(r.mediana)}</td>
                <td className="num">{r.minimo === null ? "-" : pct(r.minimo)}</td>
                <td className="num">{r.massimo === null ? "-" : pct(r.massimo)}</td>
                <td className="num">{pt(r.scarto_tipo)}</td>
                <td className="num">{pt(r.tendenza_annua)}</td>
                <td title={r.motivo} style={{ color: STABILITY_COLOR[r.giudizio] }}>
                  {r.giudizio === "pochi_anni" ? "pochi anni" : r.giudizio}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{s.regole} Passa il mouse sul giudizio per il motivo.</p>
    </>
  );
}

const MULT_LABEL: Record<string, string> = {
  p_e: "P/E",
  p_b: "P/B",
  p_fcf: "P/FCF",
  ev_ebitda: "EV/EBITDA",
  ev_sales: "EV/Vendite",
};

export function MultiplesView({ c }: { c: Comparables }) {
  const ms = Object.keys(c.stats);
  return (
    <>
      <p className="muted small">
        Calcolo n. {c.calc_run_id} · {c.peers.length} concorrenti ({c.peers.map((p) => p.name).join(", ")}) · valori in{" "}
        {c.target.currency}
      </p>
      <table className="small">
        <thead>
          <tr>
            <th>Multiplo</th>
            <th className="num">{c.target.name}</th>
            <th className="num">Concorrenti: 1° quartile</th>
            <th className="num">Mediana</th>
            <th className="num">3° quartile</th>
            <th className="num">Valore per azione alla mediana</th>
            <th className="num">Differenza dal prezzo</th>
          </tr>
        </thead>
        <tbody>
          {ms.map((m) => {
            const st = c.stats[m];
            const iv = c.implied[m];
            return (
              <tr key={m}>
                <td>{MULT_LABEL[m] ?? m}</td>
                <td className="num" title={c.target.values[m]?.reason ?? undefined}>
                  {multiple(c.target.values[m]?.value)}
                </td>
                <td className="num">{multiple(st.q1)}</td>
                <td className="num" title={st.reason ?? undefined}>
                  {multiple(st.median)}
                </td>
                <td className="num">{multiple(st.q3)}</td>
                <td className="num" title={iv?.reason ?? undefined}>
                  {money(iv?.mid, c.target.currency)}
                </td>
                <td className="num">{pct(c.upside_at_median[m])}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {Object.keys(c.excluded).length ? (
        <p className="small muted">
          Esclusi:{" "}
          {Object.entries(c.excluded)
            .map(([k, v]) => `${k} (${v})`)
            .join("; ")}
        </p>
      ) : null}
      <Warnings items={c.warnings} title="Avvisi del confronto" />
    </>
  );
}
