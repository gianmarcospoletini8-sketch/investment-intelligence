"use client";

import { useState } from "react";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api, type ReportStatement, type WeeklyReport } from "@/lib/api";
import { dateTime, money, pct } from "@/lib/format";

const AI_STATE: Record<string, string> = {
  validated: "verificato dal controllo dei numeri",
  partial: "alcune frasi tolte dal controllo dei numeri",
  in_attesa: "in attesa della risposta di Claude (arriva entro 24 ore)",
  assente: "non richiesto",
  error: "errore nella risposta",
  refused: "Claude non ha risposto",
};

function signed(x: number | null | undefined): string {
  const s = pct(x);
  return x !== null && x !== undefined && x > 0 ? `+${s}` : s;
}

function Statements({ items }: { items: ReportStatement[] }) {
  return (
    <ul className="plain">
      {items.map((a, i) => (
        <li key={i}>
          {a.testo} <span className={`badge ${a.natura === "interpretazione" ? "interpretazione" : "calcolo"}`}>{a.natura}</span>
        </li>
      ))}
    </ul>
  );
}

function Report({ r }: { r: WeeklyReport }) {
  const f = r.fatti;
  const ai = r.ai.testo;
  const week = f.simulato?.settimana;
  return (
    <div className="card">
      <h2>
        Settimana dal {f.dal} al {f.al}
      </h2>
      <p className="small muted">
        Preparato il {dateTime(r.creato)} con i dati noti a venerdi&apos; sera. Commento AI: {AI_STATE[r.ai.stato] ?? r.ai.stato}
        {r.ai.nota ? ` (${r.ai.nota})` : ""}
        {r.ai.costo_usd !== null ? `, costo ${money(r.ai.costo_usd, "USD")}` : ""}.
      </p>
      {ai ? (
        <div className="notice">
          <strong>Commento di Claude</strong>
          <Statements items={ai.sintesi} />
          {ai.da_guardare.length ? (
            <>
              <strong>Da guardare</strong>
              <Statements items={ai.da_guardare} />
            </>
          ) : null}
          <p>{ai.conclusione.testo}</p>
        </div>
      ) : null}
      <div className="tiles">
        {f.simulato ? (
          <Tile
            k="Portafoglio simulato, settimana"
            v={signed(week?.portafoglio)}
            sub={`benchmark ${signed(week?.benchmark)}; dall'inizio ${signed(f.simulato.totale)} contro ${signed(f.simulato.benchmark_totale)}`}
          />
        ) : null}
        <Tile k="Avvisi della settimana" v={String(f.avvisi.totale)} />
        <Tile k="Schede cambiate" v={String(f.schede_cambiate.length)} />
        {f.spesa_ai ? (
          <Tile k="Spesa AI del mese" v={money(f.spesa_ai.spesa, "USD")} sub={`limite ${money(f.spesa_ai.limite, "USD")}`} />
        ) : null}
      </div>
      <h3>Movimenti (rendimento totale)</h3>
      <table>
        <thead>
          <tr>
            <th>Titolo</th>
            <th>Settimana</th>
            <th>Chiusure</th>
          </tr>
        </thead>
        <tbody>
          {[...f.migliori, ...f.peggiori].map((m) => (
            <tr key={m.titolo}>
              <td>{m.titolo}</td>
              <td>{signed(m.rendimento)}</td>
              <td className="small muted">
                {m.dal} &rarr; {m.al}
              </td>
            </tr>
          ))}
          {Object.entries(f.riferimenti).map(([k, m]) => (
            <tr key={`rif-${k}`}>
              <td>{k} (riferimento)</td>
              <td>{signed(m.rendimento)}</td>
              <td className="small muted">
                {m.dal} &rarr; {m.al}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">{f.titoli_con_prezzi} titoli con prezzi aggiornati nella settimana.</p>
      {f.schede_cambiate.length ? (
        <>
          <h3>Schede decisionali cambiate</h3>
          <table>
            <thead>
              <tr>
                <th>Titolo</th>
                <th>Prima</th>
                <th>Ora</th>
                <th>Valore Base</th>
              </tr>
            </thead>
            <tbody>
              {f.schede_cambiate.map((c) => (
                <tr key={c.titolo}>
                  <td>{c.titolo}</td>
                  <td>{c.nuova ? "nuova scheda" : `${c.prima_giudizio} (${c.prima_zona})`}</td>
                  <td>
                    {c.giudizio} ({c.zona})
                  </td>
                  <td>
                    {money(c.base, c.valuta)}
                    {c.variazione_base !== null && c.variazione_base !== undefined ? ` (${signed(c.variazione_base)})` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : null}
      {f.in_zona_acquisto.length ? (
        <>
          <h3>In zona di acquisto</h3>
          <ul className="plain">
            {f.in_zona_acquisto.map((z) => (
              <li key={z.titolo}>
                <a href={`/titolo/${encodeURIComponent(z.titolo)}`}>{z.titolo}</a>: {z.zona.toLowerCase()}, {z.giudizio}; prezzo{" "}
                {money(z.prezzo, z.valuta)}, ingresso {money(z.ingresso, z.valuta)}
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {f.avvisi.testi.length ? (
        <>
          <h3>Avvisi</h3>
          <ul className="plain small">
            {f.avvisi.testi.map((t, i) => (
              <li key={i}>{t}</li>
            ))}
          </ul>
        </>
      ) : null}
      {f.da_rivedere.length ? (
        <p>
          <strong>Decisioni da rivedere:</strong>{" "}
          {f.da_rivedere.map((d) => `${d.titolo} (${d.mesi} mesi)`).join(", ")} &rarr; <a href="/diario">Diario</a>
        </p>
      ) : null}
      <details>
        <summary>Messaggio Telegram</summary>
        <pre className="small">{r.messaggio}</pre>
        <p className="small muted">
          {r.invii.length
            ? r.invii.map((s) => `${dateTime(s.il)}: ${s.inviato ? "inviato" : `non inviato (${s.nota})`}`).join("; ")
            : "Non ancora inviato: parte il sabato dalle 8."}
        </p>
      </details>
    </div>
  );
}

export default function ReportPage() {
  const r = useLoad(() => api.weeklyReports(), []);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const now = () => {
    setBusy(true);
    setErr(null);
    api
      .weeklyReportNow()
      .then(() => r.reload())
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };
  return (
    <>
      <h1>Report settimanale</h1>
      <p className="muted">
        Ogni venerdi&apos; sera, dopo l&apos;aggiornamento, la piattaforma calcola cosa e&apos; cambiato nella settimana: movimenti,
        schede decisionali, titoli in zona di acquisto, avvisi, portafoglio simulato contro il benchmark e decisioni da
        rivedere. Claude (Sonnet, in blocco a meta&apos; prezzo) scrive un breve commento usando solo questi numeri. Il
        sabato mattina il riassunto arriva su Telegram. Una settimana e&apos; un periodo breve: serve a non perdere i
        cambiamenti, non a giudicare la strategia.
      </p>
      <p>
        <button onClick={now} disabled={busy}>
          {busy ? "Calcolo in corso..." : "Rifai il report della settimana chiusa"}
        </button>{" "}
        <span className="small muted">Non manda niente su Telegram.</span>
      </p>
      <ErrorNote error={err ?? r.error} />
      {r.data && !r.data.report.length ? <p>Nessun report ancora: il primo arriva venerdi&apos; sera.</p> : null}
      {r.data?.report.map((x) => <Report key={x.id} r={x} />)}
    </>
  );
}
