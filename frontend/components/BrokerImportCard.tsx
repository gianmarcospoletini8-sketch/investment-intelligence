"use client";

import Link from "next/link";
import { useState } from "react";
import { ErrorNote } from "@/components/bits";
import { api, type BrokerImport } from "@/lib/api";
import { num } from "@/lib/format";

const n = (x: number | null, d = 2) => (x == null ? "-" : num(x, d));

/** Import dal broker (ADR 0121): legge il CSV delle operazioni nel browser, il server
 * calcola le posizioni con il costo medio ponderato. Il file non viene salvato. */
export default function BrokerImportCard({
  onUse,
}: {
  onUse: (spec: Record<string, unknown>) => void;
}) {
  const [out, setOut] = useState<BrokerImport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async (file: File | undefined) => {
    if (!file) return;
    setBusy(true);
    setError(null);
    setOut(null);
    try {
      setOut(await api.brokerImport(await file.text()));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const open = out?.posizioni.filter((p) => p.aperta) ?? [];
  const closed = out?.posizioni.filter((p) => !p.aperta) ?? [];
  return (
    <div className="card">
      <h2>Importa dal broker</h2>
      <p className="small muted">
        Scegli il file CSV delle operazioni: l&apos;esportazione
        &quot;Transazioni&quot; di Degiro, oppure un file con le colonne data,
        tipo (acquisto/vendita), isin o ticker, quantita, prezzo, valuta,
        commissioni. Il file viene letto e non salvato.
      </p>
      <input
        type="file"
        accept=".csv,text/csv"
        disabled={busy}
        onChange={(e) => void load(e.target.files?.[0])}
      />
      {busy ? <span className="small muted"> Lettura in corso...</span> : null}
      <ErrorNote error={error} />
      {out ? (
        <>
          <p className="small">
            Formato {out.formato}: {out.operazioni} operazioni lette
            {out.scartate.length
              ? `, ${out.scartate.length} righe scartate`
              : ""}
            .{" "}
            {out.non_riconosciute.length
              ? `Non riconosciuti (da aggiungere alla watchlist): ${out.non_riconosciute.join(", ")}.`
              : ""}
          </p>
          {open.length ? (
            <table>
              <thead>
                <tr>
                  <th>Strumento</th>
                  <th>Quantità</th>
                  <th>Costo medio</th>
                  <th>Prezzo attuale</th>
                  <th>Valore</th>
                  <th>Non realizzato</th>
                  <th>Realizzato</th>
                  <th>Note</th>
                </tr>
              </thead>
              <tbody>
                {open.map((p) => (
                  <tr key={p.chiave}>
                    <td className="small">
                      {p.id ? (
                        <Link href={`/titolo/${encodeURIComponent(p.id)}`}>
                          {p.id}
                        </Link>
                      ) : (
                        p.chiave
                      )}{" "}
                      <span className="muted">{p.nome ?? ""}</span>
                    </td>
                    <td>{n(p.quantita, 4)}</td>
                    <td>
                      {n(p.costo_medio)} {p.valuta}
                    </td>
                    <td className="small">
                      {n(p.prezzo_attuale)}{" "}
                      {p.prezzo_al ? (
                        <span className="muted">({p.prezzo_al})</span>
                      ) : null}
                    </td>
                    <td>{n(p.valore)}</td>
                    <td>{n(p.non_realizzato)}</td>
                    <td>{n(p.realizzato)}</td>
                    <td className="small muted">{p.avvisi.join("; ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="small muted">Nessuna posizione aperta.</p>
          )}
          {closed.length ? (
            <p className="small muted">
              Posizioni chiuse:{" "}
              {closed
                .map(
                  (p) =>
                    `${p.id ?? p.chiave} (realizzato ${n(p.realizzato)} ${p.valuta})`,
                )
                .join(", ")}
              .
            </p>
          ) : null}
          {out.scartate.length ? (
            <details className="small">
              <summary>Righe scartate</summary>
              <ul className="plain">
                {out.scartate.map((s, i) => (
                  <li key={i}>
                    {s.riga ? `Riga ${s.riga}: ` : ""}
                    {s.motivo}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
          <p className="small muted">{out.nota}</p>
          {out.specifica ? (
            <button onClick={() => onUse(out.specifica!)}>
              Usa le posizioni aperte come portafoglio (rischio dell&apos;ultimo
              anno)
            </button>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
