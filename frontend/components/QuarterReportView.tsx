"use client";

// Ultimo trimestre contro lo stesso dell'anno prima, dai depositi, e riassunto dell'AI su
// richiesta (ADR 0129).

import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type QuarterReportText } from "@/lib/api";

const LABELS: Record<string, string> = {
  ricavi: "Ricavi",
  utile_operativo: "Utile operativo",
  utile_netto: "Utile netto",
  flusso_operativo: "Flusso di cassa operativo",
  flusso_libero: "Flusso di cassa libero",
  eps_diluito: "Utile per azione (diluito)",
  margine_operativo: "Margine operativo",
  margine_netto: "Margine netto",
};

export default function QuarterReportView({
  id,
  asOf,
}: {
  id: string;
  asOf?: string;
}) {
  const d = useLoad(() => api.quarterReport(id, asOf), [id, asOf]);
  const [ai, setAi] = useState<QuarterReportText | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const r = d.data;
  if (d.error) return <ErrorNote error={d.error} />;
  if (!r) return <p className="muted small">Caricamento...</p>;

  const explain = async () => {
    setBusy(true);
    setError(null);
    try {
      setAi(await api.quarterReportExplain(id));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <p className="small muted">
        Periodo {r.periodo.dal} → {r.periodo.al}
        {r.anno_prima
          ? `, confrontato con ${r.anno_prima.dal} → ${r.anno_prima.al}`
          : ", nessuno stesso periodo dell'anno prima"}
        .
      </p>
      <table>
        <thead>
          <tr>
            <th>Voce</th>
            <th>Ora</th>
            <th>Anno prima</th>
            <th>Variazione</th>
          </tr>
        </thead>
        <tbody>
          {r.voci
            .filter((v) => v.ora !== null)
            .map((v) => (
              <tr key={v.voce}>
                <td className="small">{LABELS[v.voce] ?? v.voce}</td>
                <td>{v.ora}</td>
                <td>{v.anno_prima ?? "-"}</td>
                <td>{v.variazione ?? "-"}</td>
              </tr>
            ))}
        </tbody>
      </table>
      <p>
        <button onClick={() => void explain()} disabled={busy}>
          {busy ? "Scrivo..." : "Riassunto dell'AI"}
        </button>
      </p>
      <ErrorNote error={error} />
      {ai?.testo ? (
        <div>
          <p>{ai.testo.sintesi}</p>
          {ai.testo.positivi.length ? (
            <p className="small">
              <strong>Bene:</strong> {ai.testo.positivi.join(" ")}
            </p>
          ) : null}
          {ai.testo.negativi.length ? (
            <p className="small">
              <strong>Meno bene:</strong> {ai.testo.negativi.join(" ")}
            </p>
          ) : null}
          <p className="small muted">
            {ai.riusato
              ? "Riassunto già scritto per questi numeri, nessun costo."
              : `Costo ${ai.costo_usd.toFixed(4)} USD.`}
          </p>
        </div>
      ) : ai ? (
        <p className="small muted">{ai.nota}</p>
      ) : null}
      {r.avvisi.length ? (
        <p className="small muted">{r.avvisi.join(" ")}</p>
      ) : null}
      <p className="small muted">{r.nota}</p>
    </>
  );
}
