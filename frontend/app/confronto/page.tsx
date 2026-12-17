"use client";

import Link from "next/link";
import { useState } from "react";
import SideBySideView from "@/components/SideBySideView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type CompareText } from "@/lib/api";
import { dateTime } from "@/lib/format";

/** Confronto ragionato: due schede sugli stessi numeri, con il commento di Claude su richiesta (ADR 0084). */
export default function ComparePage() {
  const wl = useLoad(() => api.watchlist(), []);
  const stocks = (wl.data ?? []).filter((w) => w.valutabile).map((w) => w.id);
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const ready = a !== "" && b !== "" && a !== b;
  const d = useLoad(
    () => (ready ? api.compare(a, b) : Promise.resolve(null)),
    [a, b],
  );
  const [text, setText] = useState<CompareText | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const pick =
    (setter: (v: string) => void) =>
    (e: React.ChangeEvent<HTMLSelectElement>) => {
      setter(e.target.value);
      setText(null);
      setErr(null);
    };
  const ask = () => {
    setBusy(true);
    setErr(null);
    api
      .compareExplain(a, b)
      .then(setText)
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };
  const c = d.data;
  return (
    <>
      <h1>Confronto ragionato</h1>
      <p className="muted">
        Due titoli sulle stesse voci della scheda decisionale. Python dice chi è
        avanti dove la direzione è chiara; Claude spiega i compromessi, solo se
        lo chiedi. Non è un consiglio di acquisto.
      </p>
      <ErrorNote error={wl.error} />
      <div className="card">
        <h2>Affiancati: da 2 a 4 titoli o ETF</h2>
        <SideBySideView options={(wl.data ?? []).map((w) => w.id)} />
      </div>
      <h2>Confronto ragionato tra due titoli</h2>
      <div className="card">
        <label>
          Titolo A{" "}
          <select value={a} onChange={pick(setA)}>
            <option value="">scegli</option>
            {stocks.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>{" "}
        <label>
          Titolo B{" "}
          <select value={b} onChange={pick(setB)}>
            <option value="">scegli</option>
            {stocks.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        {a !== "" && a === b && (
          <p className="muted small">Scegli due titoli diversi.</p>
        )}
      </div>
      <ErrorNote error={d.error} />
      {c && (
        <div className="card">
          <h2>
            <Link href={`/titolo/${encodeURIComponent(c.a)}`}>{c.a}</Link>{" "}
            contro{" "}
            <Link href={`/titolo/${encodeURIComponent(c.b)}`}>{c.b}</Link>
          </h2>
          <p className="muted small">
            Schede del {dateTime(c.schede[c.a])} e del {dateTime(c.schede[c.b])}
            . Avanti: {c.a} su {c.vantaggi.a} voci, {c.b} su {c.vantaggi.b},
            pari su {c.vantaggi.pari}.
          </p>
          <div style={{ overflowX: "auto" }}>
            <table className="small">
              <thead>
                <tr>
                  <th>Voce</th>
                  <th className="num">{c.a}</th>
                  <th className="num">{c.b}</th>
                  <th>Avanti</th>
                </tr>
              </thead>
              <tbody>
                {c.righe.map((r) => (
                  <tr key={r.id}>
                    <td>{r.voce}</td>
                    <td
                      className="num"
                      style={{ fontWeight: r.meglio === "a" ? 700 : undefined }}
                    >
                      {r.a ?? "-"}
                    </td>
                    <td
                      className="num"
                      style={{ fontWeight: r.meglio === "b" ? 700 : undefined }}
                    >
                      {r.b ?? "-"}
                    </td>
                    <td>
                      {r.meglio === "a"
                        ? c.a
                        : r.meglio === "b"
                          ? c.b
                          : r.meglio === "pari"
                            ? "pari"
                            : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ErrorNote error={err} />
          {text?.testo && (
            <div>
              <p>{text.testo.sintesi}</p>
              <ul className="small">
                {text.testo.punti.map((p, i) => (
                  <li key={i}>
                    <strong>{p.tema}</strong> (
                    {p.a_favore === "pari"
                      ? "pari"
                      : `a favore di ${p.a_favore === "A" ? c.a : c.b}`}
                    ): {p.perche}
                  </li>
                ))}
              </ul>
              <p className="small">
                Da controllare: {text.testo.da_controllare}
              </p>
              <p className="muted small">
                {text.riusato
                  ? "Testo già scritto con gli stessi numeri: nessun costo."
                  : `Costo: ${text.costo_usd.toFixed(3)} $.`}
              </p>
            </div>
          )}
          {text && !text.testo && <p className="muted small">{text.nota}</p>}
          {c.valutabili && !text && (
            <button onClick={ask} disabled={busy}>
              {busy
                ? "Claude confronta..."
                : "Confronto ragionato (Claude, circa 2-5 centesimi)"}
            </button>
          )}
          {!c.valutabili && (
            <p className="muted small">
              Una delle due schede non è valutabile: niente commento AI.
            </p>
          )}
          <p className="muted small">{c.nota}</p>
        </div>
      )}
    </>
  );
}
