"use client";

import Link from "next/link";
import { useState } from "react";
import ScreenView from "@/components/ScreenView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type Screen } from "@/lib/api";
import { dateTime } from "@/lib/format";

// Stesso contenuto di config/screener_esempio.json.
const EXAMPLE = {
  nome: "qualita-a-prezzo-ragionevole",
  filtri: [
    { campo: "capitalizzazione", op: ">", valore: 2, unita: "mld EUR" },
    { campo: "debito_netto_ebitda", op: "<", valore: 2, unita: "x" },
    { campo: "roic", op: ">", valore: 10, unita: "%" },
    { campo: "rsi_14", op: "<", valore: 70 },
  ],
  pesi: { qualita: 0.4, convenienza: 0.3, momentum: 0.3 },
  massimo_risultati: 20,
  confidenza_minima: 0.35,
};

export default function Screener() {
  const fields = useLoad(() => api.screenerFields(), []);
  const past = useLoad(() => api.calcRuns({ model: "screener", limit: 20 }), []);
  const [text, setText] = useState(JSON.stringify(EXAMPLE, null, 2));
  const [asOf, setAsOf] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Screen | null>(null);

  const launch = async () => {
    let spec: unknown;
    try {
      spec = JSON.parse(text);
    } catch {
      setError("Il testo non e' un JSON valido.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setResult(await api.runScreen(spec, asOf || undefined));
      past.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h1>Screener</h1>
      <p className="muted">
        Regole scritte applicate ai titoli della watchlist con i soli dati noti alla data. Per ogni titolo: passa, non passa
        (e perche'), oppure non valutabile (e quale dato manca).
      </p>
      <div className="card">
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={16}
          spellCheck={false}
          style={{ width: "100%", fontFamily: "ui-monospace, monospace", fontSize: 13 }}
        />
        <p className="small">
          <label>
            Dati noti al (vuoto = oggi):{" "}
            <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
          </label>{" "}
          <button onClick={launch} disabled={busy}>
            {busy ? "Calcolo in corso..." : "Esegui lo screen"}
          </button>
        </p>
        <ErrorNote error={error} />
        <details className="small">
          <summary>Campi disponibili</summary>
          <table className="small">
            <tbody>
              {(fields.data ?? []).map((f) => (
                <tr key={f.campo}>
                  <td>
                    <code>{f.campo}</code>
                  </td>
                  <td>{f.gruppo}</td>
                  <td>{f.tipo}</td>
                  <td>{f.descrizione}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted">
            Unita': per gli importi in euro &quot;EUR&quot;, &quot;mln EUR&quot; o &quot;mld EUR&quot;; per le percentuali
            &quot;%&quot; o &quot;frazione&quot;; per i multipli &quot;x&quot;. Operatori: &lt;, &lt;=, &gt;, &gt;=, tra.
          </p>
        </details>
      </div>
      {result ? (
        <div className="card">
          <h2>
            <Link href={`/screener/${result.calc_run_id}`}>Screen n. {result.calc_run_id}</Link>: {result.name}
          </h2>
          <ScreenView s={result} />
        </div>
      ) : null}
      <div className="card">
        <h2>Screen eseguiti</h2>
        <ul className="plain small">
          {(past.data ?? []).map((r) => (
            <li key={r.id}>
              <Link href={`/screener/${r.id}`}>n. {r.id}</Link> · {dateTime(r.started_at)} · dati al{" "}
              {r.as_of?.slice(0, 10)}
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
