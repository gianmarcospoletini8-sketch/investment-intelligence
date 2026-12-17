"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorNote } from "@/components/bits";
import { api, type Absence, type AbsenceText } from "@/lib/api";
import { dateTime, pct } from "@/lib/format";

const KEY = "iip_ultima_visita";
const MIN_DAYS = 3;

function sp(x: number | null | undefined): string {
  return x == null ? "-" : `${x > 0 ? "+" : ""}${pct(x)}`;
}

function link(id: string) {
  return <Link href={`/titolo/${encodeURIComponent(id)}`}>{id}</Link>;
}

/** Cosa e' cambiato dalla tua ultima visita, se manchi da almeno 3 giorni (ADR 0083). */
export default function AbsenceSummary() {
  const [since, setSince] = useState<string | null>(null);
  const [data, setData] = useState<Absence | null>(null);
  const [text, setText] = useState<AbsenceText | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const now = new Date();
    const last = window.localStorage.getItem(KEY);
    const days = last
      ? (now.getTime() - new Date(last).getTime()) / 86_400_000
      : 0;
    if (!last || Number.isNaN(days) || days < MIN_DAYS) {
      window.localStorage.setItem(KEY, now.toISOString());
      return;
    }
    setSince(last);
    api
      .absence(last)
      .then(setData)
      .catch((e: Error) => setErr(e.message));
  }, []);

  if (!since) return null;
  const done = () => {
    window.localStorage.setItem(KEY, new Date().toISOString());
    setSince(null);
  };
  const ask = () => {
    setBusy(true);
    setErr(null);
    api
      .absenceExplain(since)
      .then(setText)
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };
  const d = data;
  return (
    <div className="card">
      <h2>Cosa ti sei perso{d ? ` in ${d.giorni} giorni` : ""}</h2>
      <p className="muted small">
        Dalla tua ultima visita, il {dateTime(since)}.
      </p>
      <ErrorNote error={err} />
      {d && (
        <>
          {d.niente_di_nuovo && (
            <p>
              Niente di importante: nessun giudizio cambiato, nessun avviso.
            </p>
          )}
          <p>
            Mercato:{" "}
            {d.mercato.map((m, i) => (
              <span key={m.indice}>
                {i > 0 ? ", " : ""}
                {m.indice} {sp(m.movimento)}
              </span>
            ))}
          </p>
          {d.posizioni.length > 0 && (
            <>
              <h3>Le tue posizioni simulate</h3>
              <table className="small">
                <tbody>
                  {d.posizioni.map((p) => (
                    <tr key={p.titolo}>
                      <td>{link(p.titolo)}</td>
                      <td className="num">{sp(p.movimento)}</td>
                      <td>{p.giudizio ?? "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
          {d.giudizi_cambiati.length > 0 && (
            <>
              <h3>Giudizi cambiati</h3>
              <ul className="small">
                {d.giudizi_cambiati.map((c) => (
                  <li key={c.titolo}>
                    {link(c.titolo)}: da &quot;{c.prima}&quot; a &quot;{c.ora}
                    &quot;
                    {c.in_portafoglio ? " (in portafoglio)" : ""}
                  </li>
                ))}
              </ul>
            </>
          )}
          {d.nuove_schede.length > 0 && (
            <p className="small">Nuove schede: {d.nuove_schede.join(", ")}.</p>
          )}
          {d.movimenti_maggiori.length > 0 && (
            <p className="small">
              Movimenti maggiori:{" "}
              {d.movimenti_maggiori.map((m, i) => (
                <span key={m.titolo}>
                  {i > 0 ? ", " : ""}
                  {link(m.titolo)} {sp(m.movimento)}
                </span>
              ))}
              {d.titoli_oltre_5 > 0
                ? ` (${d.titoli_oltre_5} titoli oltre il 5%)`
                : ""}
              .
            </p>
          )}
          {d.avvisi_totali > 0 && (
            <>
              <h3>Avvisi ({d.avvisi_totali})</h3>
              <ul className="small">
                {d.avvisi.map((a, i) => (
                  <li key={i}>
                    {dateTime(a.quando)}: {a.testo}
                  </li>
                ))}
              </ul>
            </>
          )}
          {text?.testo && <p>{text.testo}</p>}
          {text && !text.testo && <p className="muted small">{text.nota}</p>}
          <p>
            {d.stato === "ok" && !text && (
              <button onClick={ask} disabled={busy}>
                {busy
                  ? "Scrivo..."
                  : "Riassunto AI (Claude Haiku, meno di 1 centesimo)"}
              </button>
            )}{" "}
            <button onClick={done}>Ho letto</button>
          </p>
          <p className="muted small">{d.nota}</p>
        </>
      )}
    </div>
  );
}
