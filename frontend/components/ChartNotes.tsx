"use client";

import { useState } from "react";
import { ErrorNote } from "@/components/bits";
import { api, type ChartNote } from "@/lib/api";

/** Note personali sul grafico dei prezzi (ADR 0098): elenco, aggiunta e cancellazione.
 * Sono annotazioni dell'utente, non entrano in nessun calcolo. */
export default function ChartNotes({
  id,
  notes,
  error,
  onChange,
}: {
  id: string;
  notes: ChartNote[] | null;
  error: string | null;
  onChange: () => void;
}) {
  const today = new Date().toISOString().slice(0, 10);
  const [day, setDay] = useState(today);
  const [text, setText] = useState("");
  const [price, setPrice] = useState("");
  const [busy, setBusy] = useState(false);
  const [fail, setFail] = useState<string | null>(null);

  const add = async () => {
    setBusy(true);
    setFail(null);
    try {
      const prezzo = price.trim() ? Number(price.replace(",", ".")) : null;
      if (prezzo !== null && !(prezzo > 0))
        throw new Error("Il prezzo deve essere un numero maggiore di zero.");
      await api.addChartNote(id, { data: day, testo: text, prezzo });
      setText("");
      setPrice("");
      onChange();
    } catch (e) {
      setFail((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (n: ChartNote) => {
    setBusy(true);
    setFail(null);
    try {
      await api.deleteChartNote(id, n.id);
      onChange();
    } catch (e) {
      setFail((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <details className="chart-notes">
      <summary className="small">
        Le tue note sul grafico ({notes?.length ?? 0})
      </summary>
      <ErrorNote error={error ?? fail} />
      <div className="actions">
        <input
          type="date"
          value={day}
          max={today}
          onChange={(e) => setDay(e.target.value)}
          aria-label="Data della nota"
        />
        <input
          className="search"
          value={text}
          maxLength={200}
          placeholder="Es. comprato qui, risultati deludenti"
          aria-label="Testo della nota"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && text.trim()) void add();
          }}
        />
        <input
          className="search"
          style={{ width: 110 }}
          value={price}
          inputMode="decimal"
          placeholder="Prezzo (facolt.)"
          aria-label="Prezzo della nota, facoltativo"
          onChange={(e) => setPrice(e.target.value)}
        />
        <button disabled={busy || !text.trim()} onClick={() => void add()}>
          Aggiungi nota
        </button>
      </div>
      <p className="small muted">
        Le note compaiono sul grafico come rombi arancioni. Senza prezzo la nota
        si mette sulla chiusura di quel giorno. Restano solo su questo PC
        (cartella config) e non entrano in nessun calcolo.
      </p>
      {notes && notes.length > 0 ? (
        <table>
          <thead>
            <tr>
              <th>Data</th>
              <th>Prezzo</th>
              <th>Nota</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {notes.map((n) => (
              <tr key={n.id}>
                <td className="small nowrap">{n.data}</td>
                <td className="small">
                  {n.prezzo ?? <span className="muted">chiusura</span>}
                </td>
                <td className="small">{n.testo}</td>
                <td>
                  <button
                    className="link small"
                    disabled={busy}
                    onClick={() => void remove(n)}
                  >
                    togli
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </details>
  );
}
