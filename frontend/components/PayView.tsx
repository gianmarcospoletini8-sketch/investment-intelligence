"use client";

import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { num, pct } from "@/lib/format";

function mln(x: number | null | undefined): string {
  return x == null ? "-" : `${num(x / 1e6, 1)} mln $`;
}

const VERDICT: Record<string, string> = {
  allineati: "Compenso e risultati vanno di pari passo",
  misti: "Allineamento a metà",
  disallineati: "Compenso e risultati vanno in direzioni opposte",
  non_valutabile: "Non valutabile",
};

/** Compensi del capo azienda contro rendimento per l'azionista (ADR 0074). */
export default function PayView({ id, asOf }: { id: string; asOf?: string }) {
  const d = useLoad(() => api.pay(id, asOf), [id, asOf]);
  if (d.error) return <ErrorNote error={d.error} />;
  if (!d.data) return null;
  const p = d.data;
  if (!p.anni.length)
    return <p className="muted">Nessun dato sui compensi: {p.motivo}.</p>;
  return (
    <div>
      <p>
        <strong>{VERDICT[p.giudizio ?? "non_valutabile"]}</strong>
        {p.anni_confrontati
          ? ` (stesso verso in ${p.anni_stesso_verso} anni su ${p.anni_confrontati})`
          : ""}
        {p.motivo ? `: ${p.motivo}` : ""}.
        {p.batte_concorrenti != null
          ? ` Rendimento cumulato ${p.batte_concorrenti ? "migliore" : "peggiore"} dei concorrenti scelti dalla società (${num(p.tsr_finale ?? 0, 0)} contro ${num(p.tsr_concorrenti_finale ?? 0, 0)} su 100 investiti).`
          : ""}
      </p>
      {p.attenzione ? (
        <p className="warn-text">
          Attenzione: il capo azienda ha incassato più del compenso dichiarato
          mentre il titolo ha fatto peggio dei concorrenti.
        </p>
      ) : null}
      <div style={{ overflowX: "auto" }}>
        <table className="small">
          <thead>
            <tr>
              <th>Anno</th>
              <th className="num">Compenso dichiarato</th>
              <th className="num">Effettivamente pagato</th>
              <th className="num">Pagato / dichiarato</th>
              <th className="num">Rendimento titolo</th>
              <th className="num">Rendimento concorrenti</th>
              <th className="num">Utile netto</th>
              <th>Stesso verso</th>
            </tr>
          </thead>
          <tbody>
            {p.anni.map((r) => (
              <tr key={r.anno}>
                <td>{r.anno.slice(0, 4)}</td>
                <td className="num">{mln(r.peo_totale)}</td>
                <td className="num">{mln(r.peo_pagato)}</td>
                <td className="num">
                  {r.pagato_su_totale == null
                    ? "-"
                    : `${num(r.pagato_su_totale, 2)}x`}
                </td>
                <td className="num">
                  {r.rendimento_anno == null ? "-" : pct(r.rendimento_anno)}
                </td>
                <td className="num">
                  {r.rendimento_concorrenti_anno == null
                    ? "-"
                    : pct(r.rendimento_concorrenti_anno)}
                </td>
                <td className="num">
                  {r.utile_netto == null
                    ? "-"
                    : `${num(r.utile_netto / 1e6, 0)} mln $`}
                </td>
                <td>
                  {r.stesso_verso == null ? "-" : r.stesso_verso ? "sì" : "no"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">
        {p.nota} {p.regole}
      </p>
    </div>
  );
}
