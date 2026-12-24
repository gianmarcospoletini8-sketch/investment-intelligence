"use client";

import Link from "next/link";
import type { Data } from "plotly.js";
import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import { Tile, Warnings } from "@/components/bits";
import type { DecisionCard, DecisionHistory, Pillar } from "@/lib/api";
import { money, num, pct } from "@/lib/format";
import { ActionBadge, PlanView } from "@/components/PlanView";

const FACT_LABEL: Record<string, [string, "pct" | "x" | "num"]> = {
  roic: ["ROIC", "pct"],
  wacc: ["WACC", "pct"],
  margine_operativo: ["Margine operativo", "pct"],
  crescita_ricavi: ["Crescita dei ricavi", "pct"],
  debito_netto_ebitda: ["Debito netto / EBITDA", "x"],
  pe: ["P/E (ultimi 12 mesi)", "x"],
  rendimento_fcf: ["Rendimento del flusso di cassa libero", "pct"],
  crescita_implicita_nel_prezzo: ["Crescita dei ricavi implicita nel prezzo", "pct"],
  beta: ["Beta", "num"],
  volatilita_1a: ["Volatilita' (ultimo anno)", "pct"],
  perdita_massima: ["Perdita massima storica", "pct"],
  calo_peggiore_12m: ["Calo peggiore su 12 mesi", "pct"],
  momentum_12_1: ["Andamento 12 mesi (escluso l'ultimo)", "pct"],
  prezzo_su_sma200: ["Prezzo rispetto alla media a 200 giorni", "pct"],
};

function fmtFact(v: number | null, kind: "pct" | "x" | "num"): string {
  if (kind === "pct") return pct(v);
  if (kind === "x") return v === null ? "n.d." : `${num(v, 1)}x`;
  return num(v, 2);
}

function score(p: Pillar): string {
  return p.score === null ? "n.d." : num(p.score, 0);
}

export function JudgmentText({ c }: { c: DecisionCard }) {
  const strong = c.zone === "zona_ingresso" || c.zone === "sotto_bear";
  return <span style={{ fontWeight: strong ? 650 : 400 }}>{c.judgment}</span>;
}

/** Tabella di tutte le schede: una riga per titolo. */
export function DecisionTable({ cards }: { cards: DecisionCard[] }) {
  return (
    <div style={{ overflowX: "auto" }}>
      <table className="small">
        <thead>
          <tr>
            <th>Titolo</th>
            <th title="Regole fisse della piattaforma">Azione</th>
            <th style={{ minWidth: 190 }}>Giudizio</th>
            <th>Zona</th>
            <th style={{ textAlign: "right" }}>Prezzo</th>
            <th style={{ textAlign: "right" }}>Ingresso</th>
            <th style={{ textAlign: "right" }}>Distanza</th>
            <th style={{ textAlign: "right" }}>Base</th>
            <th style={{ textAlign: "right" }} title="Qualita' 0-100 rispetto al settore">
              Qualita'
            </th>
            <th style={{ textAlign: "right" }} title="Convenienza del prezzo 0-100 rispetto al settore">
              Prezzo
            </th>
            <th style={{ textAlign: "right" }} title="0-100: alto = rischio basso">
              Rischio
            </th>
            <th>Confidenza</th>
          </tr>
        </thead>
        <tbody>
          {cards.map((c) => (
            <tr key={c.id}>
              <td>
                <Link href={`/titolo/${encodeURIComponent(c.id)}`}>{c.id}</Link>
                <div className="muted">{c.sector ?? ""}</div>
              </td>
              <td>{c.piano ? <ActionBadge plan={c.piano} /> : "n.d."}</td>
              <td>
                <JudgmentText c={c} />
                {c.reasons.length ? <div className="muted">{c.reasons.join("; ")}</div> : null}
              </td>
              <td>{c.zone_label ?? "n.d."}</td>
              <td style={{ textAlign: "right" }}>{money(c.price, c.currency)}</td>
              <td style={{ textAlign: "right" }}>{money(c.entry_price, c.currency)}</td>
              <td style={{ textAlign: "right" }}>{pct(c.distance_to_entry, 0)}</td>
              <td style={{ textAlign: "right" }}>
                {money(c.values?.base, c.currency)}
                {c.method === "multipli" ? <div className="muted">dai multipli</div> : null}
              </td>
              <td style={{ textAlign: "right" }}>{score(c.quality)}</td>
              <td style={{ textAlign: "right" }}>{score(c.price_pillar)}</td>
              <td style={{ textAlign: "right" }}>{score(c.risk)}</td>
              <td>
                {c.confidence_level} ({num(c.confidence, 2)})
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Scala dei valori: fascia Bear-Bull, prezzo di ingresso, Base e prezzo attuale. */
export function ValueLadder({ c }: { c: DecisionCard }) {
  const v = c.values;
  if (!v || c.entry_price === null) return null;
  const entry = c.entry_price;
  const marks = [v.bear, v.base, v.bull, entry, c.price];
  const lo = Math.min(...marks);
  const hi = Math.max(...marks);
  const W = 1000;
  const pad = 70;
  const x = (val: number) => pad + ((val - lo) / (hi - lo || 1)) * (W - 2 * pad);
  // etichette sopra (Base, Ingresso) e sotto (Bear, Bull): se due si toccano, la seconda scende di una riga
  const near = (a: number, b: number) => Math.abs(x(a) - x(b)) < 130;
  const entryRow = near(entry, v.base) ? 2 : 1;
  const tick = (val: number, label: string, row: number, color = "#666666") => {
    const above = row > 0;
    const y = above ? 38 - 18 * (row - 1) : 88 + 18 * (-row - 1);
    return (
      <g key={label}>
        <line x1={x(val)} x2={x(val)} y1={above ? y + 4 : 66} y2={above ? 52 : y - 14} stroke={color} strokeWidth={2} />
        <text x={x(val)} y={y} textAnchor="middle" fontSize={13} fill="#191919">
          {label} {num(val, 2)}
        </text>
      </g>
    );
  };
  const zoneStart = Math.min(v.bear, entry);
  return (
    <figure style={{ margin: "8px 0", maxWidth: 900 }}>
      <svg viewBox={`0 0 ${W} 112`} width="100%" role="img" aria-label="Valori Bear, Base, Bull, prezzo di ingresso e prezzo attuale">
        <rect x={x(v.bear)} y={52} width={Math.max(2, x(v.bull) - x(v.bear))} height={14} rx={4} fill="#fde3d6" />
        <rect x={x(zoneStart)} y={52} width={Math.max(0, x(entry) - x(zoneStart))} height={14} rx={4} fill="#f9b896" />
        {tick(v.base, "Base", 1)}
        {tick(entry, "Ingresso", entryRow, "#f47230")}
        {tick(v.bear, "Bear", -1)}
        {tick(v.bull, "Bull", near(v.bull, v.bear) ? -2 : -1)}
        <circle cx={x(c.price)} cy={59} r={8} fill="#257de0" stroke="#ffffff" strokeWidth={2}>
          <title>Prezzo attuale {num(c.price, 2)}</title>
        </circle>
      </svg>
      <figcaption className="small muted">
        Fascia chiara: da Bear a Bull; parte piu&apos; scura: zona di ingresso. Il punto blu e&apos; il prezzo attuale (
        {money(c.price, c.currency)}). Valori per azione in {c.currency}, dal{" "}
        {c.method === "dcf" ? "DCF" : "confronto con i multipli dei concorrenti"}.
      </figcaption>
    </figure>
  );
}

function PillarTile({ name, p, help }: { name: string; p: Pillar; help: string }) {
  return (
    <Tile
      k={name}
      v={
        <>
          {score(p)}
          <span className="small muted">
            {" "}
            / 100{p.level ? ` · ${name === "Rischio" ? `rischio ${p.level}` : p.level}` : ""}
          </span>
        </>
      }
      sub={p.reason ?? help}
    />
  );
}

/** Scheda completa di un titolo. */
export function DecisionDetail({ c }: { c: DecisionCard }) {
  const sameCcy = c.valuta_quotazione === c.currency;
  return (
    <>
      <div className="tiles">
        <Tile k="Giudizio" v={<JudgmentText c={c} />} sub={c.zone_label ?? undefined} />
        <Tile
          k="Prezzo di ingresso"
          v={money(c.entry_price, c.currency)}
          sub={
            c.entry_price !== null
              ? `margine di sicurezza ${pct(c.margin_of_safety, 0)}${
                  !sameCcy && c.ingresso_quotazione !== null
                    ? ` · ${money(c.ingresso_quotazione, c.valuta_quotazione)} in borsa`
                    : ""
                }`
              : undefined
          }
        />
        <Tile k="Distanza dall'ingresso" v={pct(c.distance_to_entry, 1)} sub={`prezzo ${money(c.price, c.currency)}`} />
        <Tile
          k="Confidenza"
          v={
            <>
              <span className="conf">{c.confidence_level}</span> <span className="small muted">{num(c.confidence, 2)}</span>
            </>
          }
        />
      </div>
      <ValueLadder c={c} />
      {c.piano ? (
        <>
          <h3>Cosa fare</h3>
          <PlanView plan={c.piano} />
          {c.valuta_quotazione !== c.currency ? (
            <p className="small muted">
              Prezzi nella valuta del bilancio ({c.currency}). In Operativa trovi gli scaglioni nella valuta di borsa,
              con il tuo prezzo di ingresso e gli importi in euro.
            </p>
          ) : null}
        </>
      ) : null}
      <div className="tiles" style={{ marginTop: 8 }}>
        <PillarTile name="Qualita'" p={c.quality} help="ROIC, stabilita' dei margini, debito" />
        <PillarTile name="Prezzo" p={c.price_pillar} help="rendimento di utili e cassa, sconto sul DCF, storia" />
        <PillarTile name="Rischio" p={c.risk} help="alto = rischio basso: volatilita', perdita massima, beta, leva" />
        <PillarTile name="Contesto" p={c.context} help="" />
      </div>
      <p className="small muted">
        Punteggi 0-100 rispetto a: {c.compared_with || "n.d."} (50 = nella media). Qualita&apos; e prezzo restano separati:
        un&apos;ottima azienda pagata troppo resta un cattivo acquisto.
      </p>
      <div className="grid2">
        <div>
          <h3>Come e&apos; costruito il prezzo di ingresso</h3>
          <ul className="small">
            {c.values ? (
              <li>
                Valori per azione: Bear {money(c.values.bear, c.currency)}, Base {money(c.values.base, c.currency)}, Bull{" "}
                {money(c.values.bull, c.currency)} ({c.method === "dcf" ? "DCF" : "multipli dei concorrenti"}).
              </li>
            ) : null}
            {c.other_method_base !== null ? (
              <li>
                Base dell&apos;altro metodo: {money(c.other_method_base, c.currency)}
                {c.methods_gap !== null ? ` (distanza ${pct(c.methods_gap, 0)})` : ""}.
              </li>
            ) : null}
            {c.margin_reasons.map((r) => (
              <li key={r}>Margine: {r}</li>
            ))}
            {c.method_notes.map((r) => (
              <li key={r} className="muted">
                {r}
              </li>
            ))}
          </ul>
          {c.confidence_reasons.length ? (
            <>
              <h3>Perche&apos; la confidenza non e&apos; piena</h3>
              <ul className="small">
                {c.confidence_reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            </>
          ) : null}
        </div>
        <div>
          <h3>Dati della scheda</h3>
          <table className="small">
            <tbody>
              {Object.entries(FACT_LABEL).map(([k, [label, kind]]) => (
                <tr key={k}>
                  <td>{label}</td>
                  <td style={{ textAlign: "right" }}>{fmtFact(c.facts[k] ?? null, kind)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {c.reasons.length ? <Warnings title="Perche' non e' valutabile" items={c.reasons} /> : null}
      <Warnings items={c.avvisi ?? []} />
    </>
  );
}

/** Storico delle schede: prezzo, valore Base e prezzo di ingresso nel tempo, e perche'
 * il valore Base e' cambiato. */
export function DecisionHistoryView({ h }: { h: DecisionHistory }) {
  const pts = h.punti;
  if (!pts.length) return <p className="small muted">Nessuna scheda salvata: si calcola ogni notte o con il ricalcolo.</p>;
  const ccy = pts[pts.length - 1].valuta;
  const x = pts.map((p) => p.as_of);
  const band: Data[] = [
    { type: "scatter", mode: "lines", x, y: pts.map((p) => p.bull), line: { width: 0 }, hoverinfo: "skip", showlegend: false },
    {
      type: "scatter",
      mode: "lines",
      x,
      y: pts.map((p) => p.bear),
      line: { width: 0 },
      fill: "tonexty",
      fillcolor: "rgba(244,114,48,0.12)",
      name: "Da Bear a Bull",
      hoverinfo: "skip",
    },
  ] as Data[];
  return (
    <>
      {pts.length > 1 ? (
        <TimeChart
          data={[
            ...band,
            { type: "scatter", mode: "lines", x, y: pts.map((p) => p.base), name: "Valore Base", line: { color: "#f47230", width: 2 } },
            {
              type: "scatter",
              mode: "lines",
              x,
              y: pts.map((p) => p.ingresso),
              name: "Prezzo di ingresso",
              line: { color: "#f47230", width: 2, dash: "dash" },
            },
            { type: "scatter", mode: "lines", x, y: pts.map((p) => p.prezzo), name: "Prezzo", line: { color: SERIES_1, width: 2 } },
          ] as Data[]}
          layout={{
            height: 280,
            hovermode: "x unified",
            xaxis: { ...AXIS, type: "date" },
            yaxis: { ...AXIS, title: { text: ccy } },
            legend: { orientation: "h", y: -0.2 },
          }}
        />
      ) : (
        <p className="small muted">Una sola scheda salvata finora: il grafico compare dalla seconda.</p>
      )}
      {h.cambiamenti_valore.length ? (
        <>
          <h3>Perche&apos; il valore Base e&apos; cambiato</h3>
          <table className="small">
            <thead>
              <tr>
                <th>Periodo</th>
                <th style={{ textAlign: "right" }}>Base prima</th>
                <th style={{ textAlign: "right" }}>Base dopo</th>
                <th>Contributi</th>
              </tr>
            </thead>
            <tbody>
              {[...h.cambiamenti_valore].reverse().map((ch) => (
                <tr key={ch.al}>
                  <td>
                    {ch.dal.slice(0, 10)} → {ch.al.slice(0, 10)}
                  </td>
                  <td style={{ textAlign: "right" }}>{num(ch.valore_prima, 2)}</td>
                  <td style={{ textAlign: "right" }}>{num(ch.valore_dopo, 2)}</td>
                  <td>
                    {ch.contributi ? (
                      <ul className="plain">
                        {ch.contributi
                          .filter((k) => Math.abs(k.change) >= 0.005)
                          .map((k) => (
                            <li key={k.step}>
                              {k.label}: {k.change > 0 ? "+" : ""}
                              {num(k.change, 2)}
                            </li>
                          ))}
                      </ul>
                    ) : (
                      <span className="muted">{ch.motivo}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small muted">
            Ogni contributo e&apos; la variazione del valore per azione quando si sostituisce quel gruppo di ipotesi, uno alla
            volta in quest&apos;ordine; la somma e&apos; la variazione totale. Il prezzo che si muove non cambia il valore: cambia
            solo la distanza.
          </p>
        </>
      ) : null}
    </>
  );
}
