"use client";

// Arena: modalita' e strategie contro indici e gestori professionali, alle stesse regole (ADR 0090).

import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type ArenaRow, type MastersOverview } from "@/lib/api";
import { money, pct } from "@/lib/format";

const GROUPS: Record<ArenaRow["gruppo"], string> = {
  modalita: "Modalita'",
  indice: "Indice",
  professionista: "Professionista",
  strategia: "Strategia",
};

const PERIODS: { v: number | undefined; label: string }[] = [
  { v: undefined, label: "Tutto lo storico comune" },
  { v: 15, label: "Ultimi 15 anni" },
  { v: 10, label: "Ultimi 10 anni" },
  { v: 5, label: "Ultimi 5 anni" },
];

function signed(x: number | null): string {
  if (x === null) return "";
  return `${x > 0 ? "+" : ""}${pct(x)}`;
}

function Masters({ m }: { m: MastersOverview }) {
  return (
    <div className="card">
      <h2>Copia i maestri</h2>
      <p className="small muted">
        I portafogli che i grandi gestori dichiarano alla SEC ogni trimestre (moduli 13F). La strategia &quot;Copia i maestri&quot; della
        Taratura tiene i 20 titoli piu&apos; presenti fra i 10 piu&apos; pesanti di ogni gestore, usando solo i moduli gia&apos;
        pubblicati a ogni data.
      </p>
      {!m.dati ? (
        <p>{m.nota}</p>
      ) : (
        <>
          <h3>La lista di oggi</h3>
          <table className="small">
            <thead>
              <tr>
                <th>Titolo</th>
                <th>Punteggio</th>
                <th>Chi lo tiene fra i primi 10</th>
              </tr>
            </thead>
            <tbody>
              {(m.lista ?? []).map((x) => (
                <tr key={x.ticker}>
                  <td>
                    <a href={`/titolo/${encodeURIComponent(x.ticker)}`}>{x.ticker}</a>
                  </td>
                  <td>{x.punteggio.toFixed(2)}</td>
                  <td>{x.gestori.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h3>I gestori</h3>
          <div className="grid3">
            {(m.gestori ?? []).map((g) => (
              <div key={g.cik} className="trial-text">
                <h4>
                  {g.nome}
                  {g.persona ? ` (${g.persona})` : ""}
                </h4>
                <p className="small muted">
                  {g.errore
                    ? `Errore: ${g.errore}`
                    : g.ultimo_deposito
                      ? `Modulo del ${g.ultimo_deposito}${g.trimestre ? `, trimestre al ${g.trimestre}` : ""}`
                      : "Nessun modulo negli ultimi 9 mesi"}
                </p>
                <ol className="small">
                  {g.posizioni.map((p, i) => (
                    <li key={i} className={p.con_prezzi ? "" : "muted"}>
                      {p.ticker ?? p.nome} {pct(p.peso)}
                    </li>
                  ))}
                </ol>
              </div>
            ))}
          </div>
          <p className="small muted">
            Codici tradotti in ticker: {m.cusip?.con_ticker} su {m.cusip?.totali}. Titoli con prezzi: {m.prezzi?.ok}
            {m.prezzi?.senza_prezzi.length ? `; senza prezzi: ${m.prezzi.senza_prezzi.join(", ")}` : ""}.
          </p>
        </>
      )}
      <p className="small muted">{m.avvertenza}</p>
    </div>
  );
}

export default function Arena() {
  const [anni, setAnni] = useState<number | undefined>(undefined);
  const r = useLoad(() => api.arena(anni), [anni]);
  const d = r.data;
  const masters = useLoad(() => api.masters(), []);
  return (
    <>
      <h1>Arena</h1>
      <p>
        Le modalita&apos; e le strategie della piattaforma contro l&apos;indice mondiale, l&apos;S&amp;P 500 e alcuni dei gestori
        professionali piu&apos; famosi, sullo stesso periodo e con le stesse regole italiane.
      </p>
      <p className="actions">
        <span className="seg">
          {PERIODS.map((p) => (
            <button key={p.label} onClick={() => setAnni(p.v)} aria-pressed={p.v === anni}>
              {p.label}
            </button>
          ))}
        </span>
      </p>
      <ErrorNote error={r.error} />
      {r.loading ? <p className="muted">Calcolo...</p> : null}
      {d ? (
        <>
          <div className="card">
            <h2>
              Classifica dal {d.dal?.slice(0, 7) ?? "n.d."} al {d.al?.slice(0, 7) ?? "n.d."} ({d.anni} anni)
            </h2>
            <p className="small muted">
              10.000 EUR investiti all&apos;inizio; valore finale dopo bollo e imposta del 26%. &quot;Contro il mondo&quot; e&apos; la
              differenza di rendimento annuo con l&apos;indice mondiale; &quot;Meglio in entrambe le meta&apos;&quot; dice se il vantaggio
              tiene nei due periodi, non solo in uno.
            </p>
            {d.righe.length ? (
              <table className="small">
                <thead>
                  <tr>
                    <th>Posto</th>
                    <th>Concorrente</th>
                    <th>Tipo</th>
                    <th>10.000 EUR diventano</th>
                    <th>Rendimento annuo netto</th>
                    <th>Contro il mondo</th>
                    <th>Meglio in entrambe le meta&apos;</th>
                    <th>Calo massimo</th>
                  </tr>
                </thead>
                <tbody>
                  {d.righe.map((x) => {
                    const beaten = d.professionisti_battuti[x.key];
                    return (
                      <tr key={x.key} style={x.gruppo === "modalita" ? { fontWeight: 650 } : undefined}>
                        <td>{x.posto}</td>
                        <td>
                          {x.nome}
                          {x.nota ? <div className="muted" style={{ fontWeight: 400 }}>{x.nota}</div> : null}
                          {beaten ? (
                            <div className="muted" style={{ fontWeight: 400 }}>
                              meglio di {beaten.battuti} professionisti su {beaten.su}
                            </div>
                          ) : null}
                        </td>
                        <td>{GROUPS[x.gruppo]}</td>
                        <td className="nowrap">{money(x.finale_eur, "EUR")}</td>
                        <td>{pct(x.rendimento_annuo)}</td>
                        <td className={x.vs_riferimento !== null && x.vs_riferimento < 0 ? "warn-text" : ""}>
                          {x.vs_riferimento === null ? "riferimento" : signed(x.vs_riferimento)}
                        </td>
                        <td>{x.batte_riferimento_in_entrambe === null ? "" : x.batte_riferimento_in_entrambe ? "si'" : "no"}</td>
                        <td>{pct(x.calo_massimo)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            ) : (
              <p>Mancano i prezzi dell&apos;indice mondiale per fare il confronto.</p>
            )}
            {d.nucleo ? <p className="small muted">{d.nucleo}</p> : null}
            {Object.keys(d.esclusi).length || Object.keys(d.senza_dati).length ? (
              <p className="small muted">
                Fuori dal confronto:{" "}
                {Object.entries({ ...d.senza_dati, ...d.esclusi })
                  .map(([k, v]) => `${k} (${v})`)
                  .join("; ")}
                .
              </p>
            ) : null}
          </div>
          {d.spiva ? (
            <div className="card">
              <h2>Quanti professionisti battono l&apos;indice</h2>
              <p className="small muted">S&amp;P SPIVA, dati al {d.spiva.data}: quota di fondi attivi che ha fatto peggio del proprio indice.</p>
              <table className="small">
                <thead>
                  <tr>
                    <th>Categoria</th>
                    <th>Anni</th>
                    <th>Peggio dell&apos;indice</th>
                  </tr>
                </thead>
                <tbody>
                  {d.spiva.righe.map((s, i) => (
                    <tr key={i}>
                      <td>
                        <a href={s.fonte} target="_blank" rel="noreferrer">
                          {s.categoria}
                        </a>
                      </td>
                      <td>{s.anni}</td>
                      <td>{pct(s.peggio_dell_indice)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="small">
                {d.spiva.persistenza}{" "}
                <a href={d.spiva.fonte_persistenza} target="_blank" rel="noreferrer">
                  Fonte
                </a>
              </p>
              <p className="small">
                Quindi una modalita&apos; che resta vicina all&apos;indice mondiale fa gia&apos; meglio della grande maggioranza dei
                professionisti; una che lo batte in entrambe le meta&apos; sta nella piccola minoranza che ci riesce.
              </p>
            </div>
          ) : null}
          <p className="small muted">{d.avvertenza}</p>
        </>
      ) : null}
      {masters.data ? <Masters m={masters.data} /> : null}
    </>
  );
}
