"use client";

import { useState } from "react";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import {
  api,
  type NetDividends,
  type TaxCalc,
  type TaxCarry,
  type TaxLine,
  type TaxOperation,
  type TaxResult,
} from "@/lib/api";
import { money, pct } from "@/lib/format";

const KIND: Record<string, string> = {
  reddito_di_capitale: "guadagno ETF (reddito di capitale)",
  reddito_diverso: "plusvalenza (reddito diverso)",
  perdita: "minusvalenza",
  non_calcolato: "non calcolato",
};

function Lines({ lines }: { lines: TaxLine[] }) {
  if (!lines.length) return <p className="muted">Nessuna vendita.</p>;
  return (
    <table>
      <thead>
        <tr>
          <th>Giorno</th>
          <th>Titolo</th>
          <th>Risultato</th>
          <th>Tipo</th>
          <th>Zainetto usato</th>
          <th>Imposta</th>
          <th>Nota</th>
        </tr>
      </thead>
      <tbody>
        {lines.map((l, i) => (
          <tr key={i}>
            <td>{l.day}</td>
            <td>{l.instrument}</td>
            <td>{money(l.result_eur, "EUR")}</td>
            <td>{KIND[l.kind] ?? l.kind}</td>
            <td>{money(l.offset_eur, "EUR")}</td>
            <td>{money(l.tax_eur, "EUR")}</td>
            <td className="small muted">{l.note}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Bag({ items, soon }: { items: TaxCarry[]; soon: TaxCarry[] }) {
  if (!items.length) return <p className="muted">Zainetto vuoto.</p>;
  const near = new Set(soon.map((c) => `${c.year}-${c.origin}`));
  return (
    <table>
      <thead>
        <tr>
          <th>Anno</th>
          <th>Disponibile</th>
          <th>Scade il</th>
          <th>Origine</th>
        </tr>
      </thead>
      <tbody>
        {items.map((c, i) => (
          <tr key={i}>
            <td>{c.year}</td>
            <td>{money(c.amount_eur, "EUR")}</td>
            <td>
              {c.scade}
              {near.has(`${c.year}-${c.origin}`) ? <strong> (entro un anno)</strong> : null}
            </td>
            <td className="small muted">{c.origin}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Common({ r }: { r: TaxResult }) {
  return (
    <>
      {r.warnings.map((w, i) => (
        <div key={i} className="notice">
          {w}
        </div>
      ))}
      <h3>Vendite e imposte</h3>
      <Lines lines={r.lines} />
      <h3>Zainetto fiscale (minusvalenze ancora utilizzabili)</h3>
      <Bag items={r.zainetto} soon={r.in_scadenza} />
      {r.expired.length ? (
        <p className="small">Scadute senza essere usate: {r.expired.map((c) => `${c.year} ${money(c.amount_eur, "EUR")}`).join(", ")}</p>
      ) : null}
    </>
  );
}

const EMPTY: TaxOperation = {
  day: new Date().toISOString().slice(0, 10),
  instrument: "",
  category: "azione",
  side: "acquisto",
  quantity: 1,
  amount_eur: 0,
  fees_eur: 0,
};

function Calculator({ regime, categories }: { regime: string; categories: Record<string, string> }) {
  const [ops, setOps] = useState<TaxOperation[]>([{ ...EMPTY }]);
  const [bag, setBag] = useState<{ year: number; amount_eur: number }[]>([]);
  const [res, setRes] = useState<TaxCalc | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const set = (i: number, patch: Partial<TaxOperation>) => setOps(ops.map((o, j) => (j === i ? { ...o, ...patch } : o)));
  const run = () => {
    setErr(null);
    api
      .taxCalculate(regime, ops.filter((o) => o.instrument), bag)
      .then(setRes)
      .catch((e: Error) => setErr(e.message));
  };
  return (
    <div className="card">
      <h2>Calcolatore</h2>
      <p className="small muted">
        Scrivi le operazioni come nel rendiconto del broker, con il controvalore in euro (prezzo per quantita&apos; al
        cambio del giorno) e le commissioni. Il costo fiscale e&apos; il costo medio ponderato.
      </p>
      <table>
        <thead>
          <tr>
            <th>Giorno</th>
            <th>Titolo</th>
            <th>Tipo fiscale</th>
            <th>Operazione</th>
            <th>Quantita&apos;</th>
            <th>Controvalore EUR</th>
            <th>Commissioni EUR</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {ops.map((o, i) => (
            <tr key={i}>
              <td>
                <input type="date" value={o.day} onChange={(e) => set(i, { day: e.target.value })} />
              </td>
              <td>
                <input value={o.instrument} size={8} onChange={(e) => set(i, { instrument: e.target.value.toUpperCase() })} />
              </td>
              <td>
                <select value={o.category} onChange={(e) => set(i, { category: e.target.value })}>
                  {Object.entries(categories).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </td>
              <td>
                <select value={o.side} onChange={(e) => set(i, { side: e.target.value as TaxOperation["side"] })}>
                  <option value="acquisto">acquisto</option>
                  <option value="vendita">vendita</option>
                </select>
              </td>
              <td>
                <input type="number" min={0} value={o.quantity} onChange={(e) => set(i, { quantity: Number(e.target.value) })} />
              </td>
              <td>
                <input type="number" min={0} value={o.amount_eur} onChange={(e) => set(i, { amount_eur: Number(e.target.value) })} />
              </td>
              <td>
                <input type="number" min={0} value={o.fees_eur} onChange={(e) => set(i, { fees_eur: Number(e.target.value) })} />
              </td>
              <td>
                <button className="secondary" onClick={() => setOps(ops.filter((_, j) => j !== i))}>Togli</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        <button className="secondary" onClick={() => setOps([...ops, { ...EMPTY }])}>Aggiungi operazione</button>{" "}
        <button className="secondary" onClick={() => setBag([...bag, { year: new Date().getFullYear() - 1, amount_eur: 0 }])}>
          Aggiungi minusvalenza gia&apos; nello zainetto
        </button>
      </p>
      {bag.map((b, i) => (
        <p key={i}>
          Minusvalenza dell&apos;anno{" "}
          <input type="number" value={b.year} onChange={(e) => setBag(bag.map((x, j) => (j === i ? { ...x, year: Number(e.target.value) } : x)))} />{" "}
          per EUR{" "}
          <input
            type="number"
            min={0}
            value={b.amount_eur}
            onChange={(e) => setBag(bag.map((x, j) => (j === i ? { ...x, amount_eur: Number(e.target.value) } : x)))}
          />
        </p>
      ))}
      <p>
        <button onClick={run}>Calcola</button>
      </p>
      <ErrorNote error={err} />
      {res ? (
        <>
          <Tile k="Imposte totali" v={money(res.tax_total_eur, "EUR")} />
          <Common r={res} />
        </>
      ) : null}
    </div>
  );
}

function Dividends() {
  const d = useLoad<NetDividends>(() => api.netDividends(), []);
  const data = d.data;
  return (
    <div className="card">
      <h2>Dividendo netto reale</h2>
      <ErrorNote error={d.error} />
      {data ? (
        <>
          <p className="small muted">
            Quanto resta di 100 di dividendo dopo la ritenuta del Paese della societa&apos; e il{" "}
            {pct(data.aliquota_italiana, 0)} italiano, che si applica sul dividendo gia&apos; ridotto dalla ritenuta
            estera (senza credito d&apos;imposta). Modulo W-8BEN per gli USA:{" "}
            {data.w8ben ? "considerato consegnato" : "non consegnato (ritenuta 30%)"}.
          </p>
          {data.titoli.length ? (
            <table className="small">
              <thead>
                <tr>
                  <th>Titolo</th>
                  <th>Paese</th>
                  <th style={{ textAlign: "right" }}>Rendimento lordo</th>
                  <th style={{ textAlign: "right" }}>Ritenuta estera</th>
                  <th style={{ textAlign: "right" }}>Rendimento netto</th>
                  <th style={{ textAlign: "right" }}>Con il rimborso</th>
                  <th style={{ textAlign: "right" }}>Tasse in tutto</th>
                  <th>Nota</th>
                </tr>
              </thead>
              <tbody>
                {data.titoli.map((r) => (
                  <tr key={r.id}>
                    <td>
                      {r.id}
                      <div className="muted">
                        {r.pagamenti} pagamenti in 12 mesi, {money(r.dividendi_12_mesi, r.valuta)} per azione
                      </div>
                    </td>
                    <td>{r.tipo === "ETF" ? "ETF" : r.paese ?? "?"}</td>
                    <td style={{ textAlign: "right" }}>{pct(r.rendimento_lordo, 2)}</td>
                    <td style={{ textAlign: "right" }}>{pct(r.ritenuta_estera, 1)}</td>
                    <td style={{ textAlign: "right" }}>{pct(r.rendimento_netto, 2)}</td>
                    <td style={{ textAlign: "right" }}>{pct(r.rendimento_netto_con_rimborso, 2)}</td>
                    <td style={{ textAlign: "right" }}>{pct(r.aliquota_effettiva, 1)}</td>
                    <td>{r.nota}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="muted">Nessun dividendo negli ultimi 12 mesi nei dati.</p>
          )}
          <details>
            <summary className="small">Ritenute per Paese</summary>
            <table className="small">
              <thead>
                <tr>
                  <th>Paese</th>
                  <th style={{ textAlign: "right" }}>Ritenuta di base</th>
                  <th style={{ textAlign: "right" }}>Minima ottenibile</th>
                  <th>Come</th>
                </tr>
              </thead>
              <tbody>
                {data.ritenute.map((w) => (
                  <tr key={w.country}>
                    <td>{w.name}</td>
                    <td style={{ textAlign: "right" }}>{pct(w.statutory, 3)}</td>
                    <td style={{ textAlign: "right" }}>{pct(w.reduced, 1)}</td>
                    <td>{w.how}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
          <p className="small muted">{data.avvertenza}</p>
        </>
      ) : null}
    </div>
  );
}

export default function Fiscale() {
  const [regime, setRegime] = useState("amministrato");
  const p = useLoad(() => api.taxPaper(regime), [regime]);
  const sim = p.data?.simulato;
  return (
    <>
      <h1>Fiscalita&apos; italiana</h1>
      <p className="muted">
        Regole del 2026: 26% sui redditi finanziari, 12,5% sui titoli di Stato. I guadagni degli ETF sono redditi di
        capitale e pagano sempre, anche con perdite nello zainetto; le perdite degli ETF invece entrano nello zainetto
        e compensano plusvalenze di azioni, obbligazioni ed ETC. Una minusvalenza si usa entro il 31 dicembre del quarto
        anno dopo. In amministrato la banca tassa ogni vendita subito; in dichiarativo si fa il saldo dell&apos;anno.
      </p>
      <p>
        Regime:{" "}
        <select value={regime} onChange={(e) => setRegime(e.target.value)}>
          <option value="amministrato">amministrato (banca o broker italiano)</option>
          <option value="dichiarativo">dichiarativo (broker estero, quadro RT)</option>
        </select>
      </p>
      <ErrorNote error={p.error} />
      {p.data ? (
        <div className="card">
          <h2>Portafoglio simulato</h2>
          {sim ? (
            <>
              <div className="tiles">
                <Tile k="Rendimento prima delle imposte" v={pct(sim.rendimento_lordo)} />
                <Tile
                  k="Rendimento dopo le imposte"
                  v={pct(sim.rendimento_dopo_imposte)}
                  sub="pagate + da pagare se vendessi tutto oggi + bollo"
                />
                <Tile k="Imposte pagate" v={money(sim.imposte_pagate_eur, "EUR")} />
                <Tile k="Imposte se vendessi oggi" v={money(sim.imposte_latenti_eur, "EUR")} />
                <Tile k="Bollo stimato (anno in corso)" v={money(p.data.bollo_stimato_eur, "EUR")} />
              </div>
              <h3>Se vendessi oggi</h3>
              <table>
                <thead>
                  <tr>
                    <th>Titolo</th>
                    <th>Tipo fiscale</th>
                    <th>Valore</th>
                    <th>Risultato</th>
                    <th>Zainetto usato</th>
                    <th>Imposta</th>
                    <th>Netto</th>
                  </tr>
                </thead>
                <tbody>
                  {p.data.posizioni.map((x) => (
                    <tr key={x.titolo}>
                      <td>{x.titolo}</td>
                      <td>
                        {p.data!.categorie[x.categoria] ?? x.categoria}
                        {x.categoria_dedotta ? <span className="small muted"> (dedotto)</span> : null}
                      </td>
                      <td>{money(x.valore_eur, "EUR")}</td>
                      <td>{money(x.risultato_eur, "EUR")}</td>
                      <td>{money(x.zainetto_usato_eur, "EUR")}</td>
                      <td>{money(x.imposta_eur, "EUR")}</td>
                      <td>{money(x.netto_eur, "EUR")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="small muted">{p.data.nota_dividendi}</p>
            </>
          ) : (
            <p className="muted">Nessun ordine nel portafoglio simulato.</p>
          )}
          <Common r={p.data} />
          {p.data.idee_zainetto?.length ? (
            <div className="notice small">
              <strong>Per usare le minusvalenze che scadono entro un anno</strong>
              <ul className="plain">
                {p.data.idee_zainetto.map((i) => (
                  <li key={i.instrument}>
                    Vendere il {pct(i.share_to_sell, 0)} di {i.instrument}: guadagno realizzato{" "}
                    {money(i.gain_to_realize_eur, "EUR")}, zainetto usato {money(i.loss_used_eur, "EUR")}, imposta
                    risparmiata {money(i.tax_saved_eur, "EUR")}.
                  </li>
                ))}
              </ul>
              Solo guadagni di azioni, ETC e obbligazioni compensano: quelli degli ETF no. In Italia si puo&apos;
              ricomprare subito; contano commissioni e spread della doppia operazione.
            </div>
          ) : null}
          <p className="small muted">{p.data.avvertenza}</p>
        </div>
      ) : null}
      {p.data ? <Calculator regime={regime} categories={p.data.categorie} /> : null}
      <Dividends />
    </>
  );
}
