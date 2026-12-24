"use client";

import Link from "next/link";
import { useState } from "react";
import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import { ErrorNote, Tile, Warnings } from "@/components/bits";
import { ConditionsEditor, ConditionsStatus, conditionsFromRows, useConditionRows } from "@/components/ThesisConditions";
import type { Journal, JournalDecision, Paper, PaperTrade, ThesisMetrics } from "@/lib/api";
import { api } from "@/lib/api";
import { dateTime, money, num, pct } from "@/lib/format";
import { parseNumber } from "@/lib/operational";

const BENCH_COLOR = "#8a8a8a";

function eur(x: number | null | undefined, decimals = 0): string {
  const s = num(x, decimals);
  return s === "n.d." ? s : `${s} EUR`;
}

function signed(x: number | null | undefined): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return "n.d.";
  return `${x > 0 ? "+" : ""}${pct(x, 1)}`;
}

const STATUS: Record<PaperTrade["status"], string> = {
  eseguito: "eseguito",
  in_attesa: "in attesa",
  annullato: "annullato",
  non_eseguito: "non eseguito",
};

/** Modulo per un nuovo ordine simulato. */
export function PaperOrderForm({ ids, onDone }: { ids: string[]; onDone: () => void }) {
  const [titolo, setTitolo] = useState(ids[0] ?? "");
  const [lato, setLato] = useState("compra");
  const [importo, setImporto] = useState("");
  const [tutto, setTutto] = useState(false);
  const [nota, setNota] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.paperOrder({ titolo, lato, importo_eur: parseNumber(importo), tutto: lato === "vendi" && tutto, nota });
      setImporto("");
      setNota("");
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="actions">
        <label className="field">
          Titolo
          <select value={titolo} onChange={(e) => setTitolo(e.target.value)}>
            {ids.map((i) => (
              <option key={i}>{i}</option>
            ))}
          </select>
        </label>
        <label className="field">
          Operazione
          <select value={lato} onChange={(e) => setLato(e.target.value)}>
            <option value="compra">compra</option>
            <option value="vendi">vendi</option>
          </select>
        </label>
        <label className="field">
          Importo (EUR)
          <input className="num" value={importo} onChange={(e) => setImporto(e.target.value)} disabled={tutto} />
        </label>
        {lato === "vendi" ? (
          <label className="small">
            <input type="checkbox" checked={tutto} onChange={(e) => setTutto(e.target.checked)} /> vendi tutto
          </label>
        ) : null}
        <label className="field">
          Nota
          <input value={nota} onChange={(e) => setNota(e.target.value)} />
        </label>
      </div>
      <button onClick={send} disabled={busy}>
        Registra l&apos;ordine
      </button>
      <ErrorNote error={error} />
    </div>
  );
}

/** Portafoglio simulato: valore, confronto con il benchmark, posizioni, ordini. */
export function PaperView({ p, onChange }: { p: Paper; onChange: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const cancel = async (id: number) => {
    setError(null);
    try {
      await api.paperCancel(id);
      onChange();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const bench = Object.entries(p.benchmark_pesi)
    .map(([k, w]) => `${pct(w, 0)} ${k}`)
    .join(" + ");
  const x = p.curve.map((c) => c.day);
  return (
    <>
      <div className="tiles">
        <Tile k="Valore" v={eur(p.nav)} sub={`capitale iniziale ${eur(p.capital)}`} />
        <Tile k="Rendimento" v={signed(p.total_return)} sub={p.start ? `dal ${p.start}` : "nessun ordine"} />
        <Tile k="Benchmark" v={signed(p.benchmark_return)} sub={bench} />
        <Tile k="Liquidita'" v={eur(p.cash)} sub={`costi pagati ${eur(p.costs_eur, 2)}`} />
        <Tile
          k="VaR 1 giorno 97,5%"
          v={p.rischio ? pct(p.rischio.var, 2) : "n.d."}
          sub={`avviso sopra il ${pct(p.soglia_var, 1)}`}
        />
        <Tile k="Perdita massima" v={pct(p.max_drawdown, 1)} sub="dal primo ordine" />
      </div>
      {p.curve.length > 1 ? (
        <TimeChart
          data={[
            { type: "scatter", mode: "lines", x, y: p.curve.map((c) => c.nav), name: "Portafoglio simulato", line: { color: SERIES_1, width: 2 } },
            {
              type: "scatter",
              mode: "lines",
              x,
              y: p.curve.map((c) => c.benchmark),
              name: `Benchmark (${bench})`,
              line: { color: BENCH_COLOR, width: 2, dash: "dash" },
            },
          ]}
          layout={{
            height: 320,
            xaxis: AXIS,
            yaxis: { ...AXIS, title: { text: "EUR" } },
            legend: { orientation: "h", y: -0.2 },
            hovermode: "x unified",
          }}
        />
      ) : null}
      <Warnings items={p.notes} title="Note" />

      <h3>Posizioni</h3>
      {p.positions.length ? (
        <table className="small">
          <thead>
            <tr>
              <th>Titolo</th>
              <th style={{ textAlign: "right" }}>Azioni (equiv.)</th>
              <th style={{ textAlign: "right" }}>Prezzo</th>
              <th style={{ textAlign: "right" }}>Valore</th>
              <th style={{ textAlign: "right" }}>Peso</th>
              <th style={{ textAlign: "right" }}>Costo</th>
              <th style={{ textAlign: "right" }}>Risultato</th>
            </tr>
          </thead>
          <tbody>
            {p.positions.map((q) => (
              <tr key={q.instrument}>
                <td>
                  <Link href={`/titolo/${encodeURIComponent(q.instrument)}`}>{q.instrument}</Link>
                </td>
                <td style={{ textAlign: "right" }}>{num(q.shares, 2)}</td>
                <td style={{ textAlign: "right" }}>{money(q.price, q.currency)}</td>
                <td style={{ textAlign: "right" }}>{eur(q.value_eur)}</td>
                <td style={{ textAlign: "right" }}>{pct(q.weight, 1)}</td>
                <td style={{ textAlign: "right" }}>{eur(q.cost_eur)}</td>
                <td style={{ textAlign: "right" }}>{eur(q.unrealized_eur)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="small muted">Nessuna posizione.</p>
      )}

      <h3>Ordini</h3>
      <ErrorNote error={error} />
      {p.trades.length ? (
        <table className="small">
          <thead>
            <tr>
              <th>Scritto</th>
              <th>Titolo</th>
              <th>Operazione</th>
              <th>Stato</th>
              <th style={{ textAlign: "right" }}>Prezzo</th>
              <th style={{ textAlign: "right" }}>Importo</th>
              <th style={{ textAlign: "right" }}>Costi</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {p.trades.map((t) => (
              <tr key={t.order_id}>
                <td>{t.decided}</td>
                <td>{t.instrument}</td>
                <td>
                  {t.side}
                  {t.nota_ordine ? <div className="muted">{t.nota_ordine}</div> : null}
                </td>
                <td>
                  {STATUS[t.status]}
                  {t.executed ? <div className="muted">apertura del {t.executed}</div> : null}
                  {t.note ? <div className="muted">{t.note}</div> : null}
                </td>
                <td style={{ textAlign: "right" }}>{num(t.price, 2)}</td>
                <td style={{ textAlign: "right" }}>{eur(t.amount_eur)}</td>
                <td style={{ textAlign: "right" }}>{eur(t.costs_eur, 2)}</td>
                <td>
                  {t.status === "in_attesa" ? (
                    <button className="link" onClick={() => cancel(t.order_id)}>
                      annulla
                    </button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="small muted">Nessun ordine ancora.</p>
      )}
      <p className="small muted">{p.avvertenza}</p>
    </>
  );
}

const ACTIONS = [
  ["compro", "Compro"],
  ["non_compro", "Non compro"],
  ["aspetto", "Aspetto"],
  ["vendo", "Vendo"],
];

/** Modulo per registrare una decisione nel diario. */
export function JournalForm({
  ids,
  initial,
  checklistId,
  metrics,
  onDone,
}: {
  ids: string[];
  initial?: string;
  checklistId?: number | null;
  metrics?: ThesisMetrics;
  onDone: () => void;
}) {
  const [rows, setRows] = useConditionRows();
  const [titolo, setTitolo] = useState(initial ?? ids[0] ?? "");
  const [azione, setAzione] = useState("non_compro");
  const [tesi, setTesi] = useState("");
  const [uscita, setUscita] = useState("");
  const [nota, setNota] = useState("");
  const [simulato, setSimulato] = useState("");
  const [vendiSim, setVendiSim] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [held, setHeld] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const send = async () => {
    setBusy(true);
    setError(null);
    setHeld(null);
    try {
      const out = await api.journalAdd({
        titolo,
        azione,
        tesi,
        uscita,
        nota,
        checklist_id: checklistId ?? null,
        ordine_simulato_eur: azione === "compro" ? parseNumber(simulato) : null,
        vendi_simulato: azione === "vendo" && vendiSim,
        condizioni: metrics && rows.length ? conditionsFromRows(rows, metrics) : null,
      });
      if (out.in_attesa) {
        setHeld(
          `Acquisto fuori piano (${(out.motivi ?? []).join("; ")}): resta in attesa fino a ${new Date(
            out.pronto_dal ?? "",
          ).toLocaleString("it-IT")}, poi potrai confermarlo o lasciarlo perdere.`,
        );
      }
      setRows([]);
      setTesi("");
      setUscita("");
      setNota("");
      setSimulato("");
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <div className="actions">
        <label className="field">
          Titolo
          <select value={titolo} onChange={(e) => setTitolo(e.target.value)}>
            {ids.map((i) => (
              <option key={i}>{i}</option>
            ))}
          </select>
        </label>
        <label className="field">
          Decisione
          <select value={azione} onChange={(e) => setAzione(e.target.value)}>
            {ACTIONS.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        {azione === "compro" ? (
          <label className="field">
            Anche nel portafoglio simulato (EUR, vuoto = no)
            <input className="num" value={simulato} onChange={(e) => setSimulato(e.target.value)} />
          </label>
        ) : null}
        {azione === "vendo" ? (
          <label className="small">
            <input type="checkbox" checked={vendiSim} onChange={(e) => setVendiSim(e.target.checked)} /> vendi tutto anche nel
            simulato
          </label>
        ) : null}
      </div>
      <label className="field">
        Perche&apos;, in una o due frasi
        <textarea rows={2} value={tesi} onChange={(e) => setTesi(e.target.value)} />
      </label>
      <label className="field">
        Cosa ti farebbe cambiare idea (condizione di uscita o di ingresso)
        <textarea rows={2} value={uscita} onChange={(e) => setUscita(e.target.value)} />
      </label>
      {metrics ? (
        <div className="field">
          Condizioni misurabili della tesi (facoltative): ogni notte si confrontano con la scheda del titolo e, se una
          non regge piu&apos;, arriva un avviso su Telegram
          <ConditionsEditor metrics={metrics} rows={rows} setRows={setRows} />
        </div>
      ) : null}
      <label className="field">
        Nota
        <input value={nota} onChange={(e) => setNota(e.target.value)} />
      </label>
      {checklistId ? <p className="small muted">Collegata alla checklist n. {checklistId}.</p> : null}
      <button onClick={send} disabled={busy}>
        Registra la decisione
      </button>
      {held ? <div className="notice">{held}</div> : null}
      <ErrorNote error={error} />
    </div>
  );
}

function ReviewEditor({ d, months, onDone }: { d: JournalDecision; months: number; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  if (!open)
    return (
      <button className="link" onClick={() => setOpen(true)}>
        scrivi la revisione
      </button>
    );
  return (
    <div>
      <textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} style={{ width: "100%" }} />
      <button
        className="link"
        onClick={async () => {
          try {
            await api.journalReview(d.id, months, text);
            onDone();
          } catch (e) {
            setError((e as Error).message);
          }
        }}
      >
        salva
      </button>
      <ErrorNote error={error} />
    </div>
  );
}

/** Elenco delle decisioni con le revisioni a 3, 6 e 12 mesi. */
export function JournalList({ j, onChange }: { j: Journal; onChange: () => void }) {
  if (!j.decisioni.length) return <p className="small muted">Nessuna decisione registrata.</p>;
  return (
    <>
      {j.decisioni.map((d) => (
        <div key={d.id} className="tile" style={{ marginBottom: 12 }}>
          <div className="actions" style={{ justifyContent: "space-between" }}>
            <strong>
              <Link href={`/titolo/${encodeURIComponent(d.titolo)}`}>{d.titolo}</Link>: {d.azione_testo}
            </strong>
            <span className="small muted">
              n. {d.id}, {dateTime(d.creata)}, prezzo {money(d.prezzo, d.valuta)}
              {d.ordine_simulato ? `, ordine simulato n. ${d.ordine_simulato}` : ""}
            </span>
          </div>
          {d.tesi ? <p style={{ margin: "6px 0" }}>{d.tesi}</p> : <p className="small muted">Nessuna tesi scritta.</p>}
          {d.uscita ? <p className="small">Cambio idea se: {d.uscita}</p> : null}
          <ConditionsStatus id={d.id} conds={d.condizioni ?? []} metrics={j.metriche_tesi ?? {}} onChange={onChange} />
          {d.correzioni.length ? (
            <p className="small muted">Corretta il {d.correzioni.map((c) => dateTime(c.il)).join(", ")}.</p>
          ) : null}
          <table className="small">
            <thead>
              <tr>
                <th>Revisione</th>
                <th style={{ textAlign: "right" }}>Titolo</th>
                <th style={{ textAlign: "right" }}>Benchmark</th>
                <th>Esito</th>
                <th>La tua nota</th>
              </tr>
            </thead>
            <tbody>
              {d.revisioni.map((r) => (
                <tr key={r.months}>
                  <td>
                    {r.months} mesi
                    <div className="muted">{r.reached ? `il ${r.due}` : `dal ${r.due}, per ora provvisoria`}</div>
                  </td>
                  <td style={{ textAlign: "right" }}>{signed(r.stock_return)}</td>
                  <td style={{ textAlign: "right" }}>{signed(r.benchmark_return)}</td>
                  <td>{r.outcome_label}</td>
                  <td>
                    {r.nota ?? (r.reached ? <ReviewEditor d={d} months={r.months} onDone={onChange} /> : <span className="muted">-</span>)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      <p className="small muted">
        Esito: per &quot;compro&quot; e&apos; a favore se il titolo ha battuto il benchmark; per &quot;non compro&quot;,
        &quot;aspetto&quot; e &quot;vendo&quot; se ha fatto peggio. Entro 2 punti la differenza e&apos; trascurabile.
        Misura il risultato, non la qualita&apos; della decisione: per questo serve anche la tua nota.
      </p>
    </>
  );
}
