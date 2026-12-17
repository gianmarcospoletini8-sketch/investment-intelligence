"use client";

import Link from "next/link";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num } from "@/lib/format";

/** Concorrenti automatici per settore SIC e dimensione (ADR 0073). */
export default function PeersView({ id, asOf }: { id: string; asOf?: string }) {
  const d = useLoad(() => api.peers(id, asOf), [id, asOf]);
  if (d.error) return <ErrorNote error={d.error} />;
  if (!d.data) return null;
  const p = d.data;
  return (
    <details open={!p.scelti_a_mano.length}>
      <summary className="small">
        Concorrenti automatici
        {p.settore ? ` (settore SIC ${p.settore.sic}: ${p.settore.descrizione})` : ""}
      </summary>
      {p.concorrenti.length ? (
        <table className="small">
          <thead>
            <tr>
              <th>Titolo</th>
              <th>Società</th>
              <th className="num">Ricavi rispetto a {id}</th>
              <th>Perché</th>
            </tr>
          </thead>
          <tbody>
            {p.concorrenti.map((c) => (
              <tr key={c.id}>
                <td>
                  <Link href={`/titolo/${encodeURIComponent(c.id)}`}>{c.id}</Link>
                </td>
                <td>{c.nome}</td>
                <td className="num">{c.ricavi_rispetto == null ? "-" : `${num(c.ricavi_rispetto, 1)}×`}</td>
                <td>{c.perche}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="small muted">Nessuno trovato{p.motivo ? `: ${p.motivo}` : ""}.</p>
      )}
      <p className="small muted">{p.nota}</p>
    </details>
  );
}
