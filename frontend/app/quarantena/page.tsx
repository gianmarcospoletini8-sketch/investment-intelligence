"use client";

import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { dateTime } from "@/lib/format";

/** Revisione della quarantena: decidere in blocco i dati rifiutati dai controlli (ADR 0086). */
export default function QuarantinePage() {
  const d = useLoad(() => api.quarantine(), []);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const act = (chiave: string, azione: "scarta" | "accetta") => {
    setBusy(chiave);
    setErr(null);
    api
      .quarantineResolve(chiave, azione)
      .then((r) => {
        setDone(
          azione === "accetta"
            ? `${r.righe} righe accettate, ${r.prezzi_salvati} prezzi salvati.`
            : `${r.righe} righe scartate.`,
        );
        d.reload();
      })
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(null));
  };
  return (
    <>
      <h1>Revisione della quarantena</h1>
      <p className="muted">
        Dati che i controlli automatici hanno messo da parte invece di salvarli:
        prezzi con salti strani, fonti in disaccordo, valori in un formato
        inatteso. Sono raggruppati per fonte e tipo di motivo, così decidi una
        volta per tutto il gruppo.
      </p>
      <ErrorNote error={d.error ?? err} />
      {done && <p className="small">{done}</p>}
      {d.data && (
        <>
          <p>
            <strong>{d.data.righe_aperte}</strong> righe da decidere in{" "}
            <strong>{d.data.gruppi.length}</strong> gruppi.
          </p>
          {d.data.gruppi.map((g) => (
            <div className="card" key={g.chiave}>
              <h2 style={{ fontSize: "1rem" }}>
                {g.fonte}: {g.motivo}
              </h2>
              <p className="small muted">
                {g.righe} righe su {g.entita} dati diversi, dal{" "}
                {dateTime(g.dal)} al {dateTime(g.al)}.
                {g.ripristinabili > 0
                  ? ` ${g.ripristinabili} sono prezzi giornalieri che si possono rimettere.`
                  : ""}
              </p>
              <ul className="small">
                {g.esempi.map((e, i) => (
                  <li key={i}>
                    <code>{e.entita}</code>: {e.motivo}
                  </li>
                ))}
              </ul>
              <button
                onClick={() => act(g.chiave, "scarta")}
                disabled={busy !== null}
              >
                Scarta il gruppo
              </button>{" "}
              {g.ripristinabili > 0 && (
                <button
                  onClick={() => act(g.chiave, "accetta")}
                  disabled={busy !== null}
                >
                  Accetta e salva i prezzi
                </button>
              )}
            </div>
          ))}
          <p className="muted small">{d.data.nota}</p>
        </>
      )}
    </>
  );
}
