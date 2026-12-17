"use client";

import { useState } from "react";
import { ErrorNote } from "@/components/bits";
import { api, type JournalWait } from "@/lib/api";

const ESITO: Record<JournalWait["esito"], string> = {
  aperta: "in attesa",
  confermata: "confermato",
  annullata: "lasciato perdere",
};

/** Acquisti fuori piano in pausa per il periodo di riflessione (ADR 0060). */
export function JournalWaits({ waits, onChange }: { waits: JournalWait[]; onChange: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  if (!waits.length) return <p className="small muted">Nessun acquisto fuori piano finora.</p>;

  const act = async (id: number, f: () => Promise<unknown>) => {
    setBusy(id);
    setError(null);
    try {
      await f();
      onChange();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div>
      <table>
        <thead>
          <tr>
            <th>Titolo</th>
            <th>Scritto il</th>
            <th>Perché è fuori piano</th>
            <th>Tesi</th>
            <th>Stato</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {waits.map((w) => (
            <tr key={w.id}>
              <td>{w.titolo}</td>
              <td>{new Date(w.creata).toLocaleString("it-IT")}</td>
              <td>{w.motivi.join("; ")}</td>
              <td>{w.tesi || "-"}</td>
              <td>
                {w.esito === "aperta"
                  ? w.pronto
                    ? "attesa finita"
                    : `mancano ${w.ore_mancanti} ore`
                  : ESITO[w.esito]}
                {w.decisione ? ` (decisione n. ${w.decisione})` : ""}
              </td>
              <td>
                {w.esito === "aperta" ? (
                  <div className="actions">
                    <button
                      disabled={!w.pronto || busy === w.id}
                      onClick={() => act(w.id, () => api.journalWaitConfirm(w.id))}
                    >
                      Confermo l&apos;acquisto
                    </button>
                    <button disabled={busy === w.id} onClick={() => act(w.id, () => api.journalWaitCancel(w.id, ""))}>
                      Lascio perdere
                    </button>
                  </div>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <ErrorNote error={error} />
    </div>
  );
}
