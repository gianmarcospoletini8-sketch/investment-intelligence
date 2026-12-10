"use client";

import Link from "next/link";
import { useState } from "react";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import type { AlertEntry, BuyAnswers, BuyCheck, CheckItem, OperationalRow, SizingRules } from "@/lib/api";
import { api } from "@/lib/api";
import { dateTime, money, num, pct } from "@/lib/format";
import { OUTCOME_MARK, STATE_MARK, parseNumber } from "@/lib/operational";
import { ActionBadge, TrancheList } from "@/components/PlanView";

function eur(x: number | null | undefined, decimals = 0): string {
  const s = num(x, decimals);
  return s === "n.d." ? s : `${s} EUR`;
}

/** Il tuo prezzo di ingresso: mostra, modifica, togli. */
function EntryEditor({ row, onSaved }: { row: OperationalRow; onSaved: () => void }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(row.personal_entry !== null ? num(row.personal_entry, 2) : "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const save = async (value: number | null) => {
    setBusy(true);
    setError(null);
    try {
      await api.setEntryPrice(row.id, value);
      setEditing(false);
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!editing) {
    return (
      <div>
        {row.personal_entry !== null ? money(row.personal_entry, row.currency) : <span className="muted">nessuno</span>}
        <div>
          <button className="link" onClick={() => setEditing(true)}>
            {row.personal_entry !== null ? "modifica" : "scrivi"}
          </button>
          {row.personal_entry !== null ? (
            <button className="link" onClick={() => save(null)} disabled={busy}>
              togli
            </button>
          ) : null}
        </div>
      </div>
    );
  }
  const parsed = parseNumber(text);
  return (
    <div>
      <input
        className="num"
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={row.computed_entry !== null ? num(row.computed_entry, 2) : "prezzo"}
        aria-label={`Il tuo prezzo di ingresso per ${row.id} in ${row.currency}`}
        autoFocus
      />
      <div>
        <button className="link" onClick={() => parsed !== null && parsed > 0 && save(parsed)} disabled={busy || !parsed || parsed <= 0}>
          salva
        </button>
        <button className="link" onClick={() => setEditing(false)}>
          annulla
        </button>
      </div>
      <ErrorNote error={error} />
    </div>
  );
}

/** Tabella della watchlist operativa: una riga per titolo, dal piu' vicino al prezzo di ingresso. */
export function OperationalTable({ rows, onChange }: { rows: OperationalRow[]; onChange: () => void }) {
  return (
    <div style={{ overflowX: "auto" }}>
      <table className="small">
        <thead>
          <tr>
            <th>Titolo</th>
            <th title="Regole fisse della piattaforma: compra a scaglioni, verifica, non comprare, vendi o riduci">
              Azione
            </th>
            <th title="Prezzi a cui comprare ogni parte della posizione (dal prezzo di ingresso che vale)">
              Scaglioni
            </th>
            <th>Giudizio</th>
            <th style={{ textAlign: "right" }}>Prezzo</th>
            <th style={{ textAlign: "right" }} title="Base x (1 - margine di sicurezza), dalla scheda">
              Ingresso calcolato
            </th>
            <th style={{ textAlign: "right" }}>Il tuo ingresso</th>
            <th style={{ textAlign: "right" }} title="Prezzo / ingresso che vale - 1: negativo = sotto l'ingresso">
              Distanza
            </th>
            <th style={{ textAlign: "right" }} title="Rischio accettato / calo plausibile, entro i tetti">
              Quanto
            </th>
            <th style={{ textAlign: "right" }}>Azioni</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>
                <Link href={`/titolo/${encodeURIComponent(r.id)}`}>{r.id}</Link>
                <div className="muted">{r.sector ?? ""}</div>
              </td>
              <td>
                <ActionBadge plan={r.piano} />
                <div className="muted" style={{ maxWidth: 220 }}>{r.piano.reasons.join("; ")}</div>
              </td>
              <td>
                <TrancheList plan={r.piano} compact />
              </td>
              <td>
                {r.judgment}
                <div className="muted">{r.zone_label ?? ""}</div>
              </td>
              <td style={{ textAlign: "right" }}>{money(r.price, r.currency)}</td>
              <td style={{ textAlign: "right" }}>{money(r.computed_entry, r.currency)}</td>
              <td style={{ textAlign: "right" }}>
                <EntryEditor key={`${r.id}-${r.personal_entry}`} row={r} onSaved={onChange} />
              </td>
              <td style={{ textAlign: "right" }}>
                <span style={{ fontWeight: r.distance_to_entry !== null && r.distance_to_entry <= 0 ? 650 : 400 }}>
                  {r.distance_to_entry === null
                    ? "n.d."
                    : `${r.distance_to_entry > 0 ? "+" : ""}${pct(r.distance_to_entry, 0)}`}
                </span>
                <div className="muted">{r.entry_source === "tuo" ? "dal tuo" : r.entry_source ? "dal calcolato" : ""}</div>
              </td>
              {r.evaluable ? (
                <>
                  <td style={{ textAlign: "right" }}>
                    {pct(r.sizing.weight, 1)}
                    <div className="muted">{eur(r.sizing.amount_eur)}</div>
                  </td>
                  <td style={{ textAlign: "right" }}>{r.sizing.shares ?? "n.d."}</td>
                </>
              ) : (
                <td colSpan={2} className="muted" style={{ textAlign: "right" }}>
                  scheda non valutabile
                </td>
              )}
              <td>
                <Link href={`/titolo/${encodeURIComponent(r.id)}#prima-di-comprare`}>checklist</Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Avvisi registrati negli ultimi giorni (gli stessi inviati su Telegram). */
export function AlertList({ items }: { items: AlertEntry[] }) {
  if (!items.length) return <p className="small muted">Nessun avviso negli ultimi 30 giorni.</p>;
  return (
    <table className="small">
      <thead>
        <tr>
          <th>Quando</th>
          <th>Titolo</th>
          <th>Avviso</th>
          <th>Telegram</th>
        </tr>
      </thead>
      <tbody>
        {items.map((a) => (
          <tr key={a.id}>
            <td style={{ whiteSpace: "nowrap" }}>{dateTime(a.creato)}</td>
            <td>{a.titolo}</td>
            <td>{a.testo}</td>
            <td title={a.nota}>{a.inviato ? "inviato" : <span className="muted">non inviato</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function RulesNote({ r }: { r: SizingRules }) {
  return (
    <p className="small muted">
      Quanto = rischio accettato ({pct(r.risk_per_position, 0)} del capitale di {eur(r.capital_eur)}) diviso il calo
      plausibile del titolo (il peggiore su 12 mesi nella storia, mai meno del 25%), con tetti del{" "}
      {pct(r.max_stock, 0)} per titolo e del {pct(r.max_sector, 0)} per settore. Le regole si cambiano nel file .env
      (IIP_DECISION_CAPITAL_EUR, IIP_DECISION_RISK_PER_POSITION).
    </p>
  );
}

function Mark({ state }: { state: CheckItem["state"] }) {
  const m = STATE_MARK[state];
  return (
    <span style={{ color: m.tone, fontWeight: 650, whiteSpace: "nowrap" }}>
      <span aria-hidden="true">{m.icon}</span> {m.label}
    </span>
  );
}

function CheckList({ items }: { items: CheckItem[] }) {
  return (
    <table className="small">
      <tbody>
        {items.map((i) => (
          <tr key={i.key}>
            <td style={{ width: 110 }}>
              <Mark state={i.state} />
            </td>
            <td>
              {i.label}
              <div className="muted">{i.detail}</div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const EMPTY: BuyAnswers = {
  tesi: "",
  uscita: "",
  capisco_azienda: false,
  reggo_calo: false,
  non_fretta: false,
  letto_contro: false,
};

function CheckResultView({ r }: { r: BuyCheck }) {
  const auto = r.voci.filter((i) => i.automatic);
  const mine = r.voci.filter((i) => !i.automatic);
  const s = r.dimensione;
  return (
    <>
      <div className="tiles" style={{ margin: "12px 0" }}>
        <Tile k="Esito" v={<Mark state={OUTCOME_MARK[r.esito]} />} sub={r.esito_testo} />
        <Tile
          k="Importo"
          v={eur(r.importo_eur)}
          sub={r.azioni !== null ? `${r.azioni} azioni a ${eur(r.prezzo_eur, 2)}` : "azioni n.d."}
        />
        <Tile k="Suggerito" v={eur(s.amount_eur)} sub={`${pct(s.weight, 1)} del capitale`} />
        <Tile
          k="Perdita se il calo si ripete"
          v={eur(r.importo_eur * s.plausible_drop)}
          sub={`calo plausibile ${pct(s.plausible_drop, 0)}`}
        />
      </div>
      {s.limited_by.length || s.notes.length ? (
        <p className="small muted">{[...s.limited_by.map((l) => `fermato dal ${l}`), ...s.notes].join("; ")}</p>
      ) : null}
      <div className="grid2">
        <div>
          <h3>Controlli automatici</h3>
          <CheckList items={auto} />
        </div>
        <div>
          <h3>Le tue risposte</h3>
          <CheckList items={mine} />
        </div>
      </div>
      <p className="small muted">{r.avvertenza}</p>
    </>
  );
}

/** Checklist prima di un acquisto, nella pagina del titolo. */
export function BuyChecklist({ id }: { id: string }) {
  const history = useLoad(() => api.buyChecks(id), [id]);
  const [answers, setAnswers] = useState<BuyAnswers>(EMPTY);
  const [amount, setAmount] = useState("");
  const [inStock, setInStock] = useState("");
  const [inSector, setInSector] = useState("");
  const [result, setResult] = useState<BuyCheck | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async (save: boolean) => {
    setBusy(true);
    setError(null);
    try {
      const r = await api.buyCheck(id, {
        importo_eur: parseNumber(amount),
        gia_nel_titolo_eur: parseNumber(inStock),
        gia_nel_settore_eur: parseNumber(inSector),
        risposte: answers,
        salva: save,
      });
      setResult(r);
      if (save) history.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const flag = (key: keyof BuyAnswers, label: string) => (
    <label className="small" style={{ display: "block", margin: "4px 0" }}>
      <input
        type="checkbox"
        checked={answers[key] as boolean}
        onChange={(e) => setAnswers({ ...answers, [key]: e.target.checked })}
      />{" "}
      {label}
    </label>
  );
  const drop = result?.dimensione.plausible_drop;

  return (
    <>
      <p className="small muted">
        Da compilare prima di decidere un acquisto: i controlli automatici usano l&apos;ultima scheda, le domande le
        rispondi tu. Puoi provarla quante volte vuoi; &quot;Salva&quot; la registra com&apos;e&apos;, con data, e non si
        modifica piu&apos;.
      </p>
      <div className="grid2">
        <div>
          <label className="field">
            Importo che pensi di investire (EUR, vuoto = suggerito)
            <input className="num" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="suggerito" />
          </label>
          <label className="field">
            Quanto hai gia&apos; in questo titolo (EUR, vuoto = dal portafoglio simulato)
            <input className="num" value={inStock} onChange={(e) => setInStock(e.target.value)} placeholder="dal simulato" />
          </label>
          <label className="field">
            Quanto hai gia&apos; nel suo settore (EUR, vuoto = dal portafoglio simulato)
            <input className="num" value={inSector} onChange={(e) => setInSector(e.target.value)} placeholder="dal simulato" />
          </label>
        </div>
        <div>
          <label className="field">
            Perche&apos; compri, in una o due frasi
            <textarea rows={2} value={answers.tesi} onChange={(e) => setAnswers({ ...answers, tesi: e.target.value })} />
          </label>
          <label className="field">
            A quale condizione venderesti (fatti dell&apos;azienda, non solo prezzo)
            <textarea rows={2} value={answers.uscita} onChange={(e) => setAnswers({ ...answers, uscita: e.target.value })} />
          </label>
          {flag("capisco_azienda", "Capisco come guadagna l'azienda")}
          {flag("reggo_calo", `Reggerei un calo del ${drop !== undefined ? pct(drop, 0) : "calo plausibile"} senza vendere per paura`)}
          {flag("non_fretta", "Non compro per una notizia o perche' e' appena salito")}
          {flag("letto_contro", "Ho letto almeno un motivo per cui il mercato puo' avere ragione")}
        </div>
      </div>
      <div className="actions" style={{ marginTop: 10 }}>
        <button onClick={() => run(false)} disabled={busy}>
          Controlla
        </button>
        <button className="secondary" onClick={() => run(true)} disabled={busy}>
          Salva la checklist
        </button>
        {result?.salvata_id ? (
          <span className="small muted">
            Salvata.{" "}
            <Link href={`/diario?titolo=${encodeURIComponent(id)}&checklist=${result.salvata_id}`}>
              Registra la decisione nel diario
            </Link>
          </span>
        ) : null}
      </div>
      <ErrorNote error={error} />
      {result ? <CheckResultView r={result} /> : null}
      {history.data?.length ? (
        <>
          <h3>Checklist salvate</h3>
          <table className="small">
            <thead>
              <tr>
                <th>Data</th>
                <th>Esito</th>
                <th style={{ textAlign: "right" }}>Importo</th>
                <th style={{ textAlign: "right" }}>Prezzo</th>
                <th>Tesi</th>
              </tr>
            </thead>
            <tbody>
              {history.data.map((h) => (
                <tr key={h.salvata_id}>
                  <td>{dateTime(h.salvata_il)}</td>
                  <td>
                    <Mark state={OUTCOME_MARK[h.esito]} />
                  </td>
                  <td style={{ textAlign: "right" }}>{eur(h.importo_eur)}</td>
                  <td style={{ textAlign: "right" }}>{money(h.prezzo, h.valuta)}</td>
                  <td>{h.risposte.tesi || <span className="muted">nessuna</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : null}
    </>
  );
}
