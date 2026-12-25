"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type UcitsEtf } from "@/lib/api";
import { num, pct } from "@/lib/format";

type Order = "categoria" | "ter" | "dimensione";

function sorted(rows: UcitsEtf[], order: Order): UcitsEtf[] {
  if (order === "ter") return [...rows].sort((a, b) => a.ter - b.ter);
  if (order === "dimensione") return [...rows].sort((a, b) => b.dimensione_mln_eur - a.dimensione_mln_eur);
  return rows; // l'elenco e' gia' per categoria
}

/** I 100 ETF europei scelti (ADR 0151): filtro per categoria e testo, ordine per costo o dimensione. */
export function UcitsList() {
  const { data, error, loading } = useLoad(() => api.ucitsList(), []);
  const [category, setCategory] = useState("");
  const [text, setText] = useState("");
  const [order, setOrder] = useState<Order>("categoria");
  const all = useMemo(() => data?.etf ?? [], [data]);
  const categories = useMemo(() => Array.from(new Set(all.map((e) => e.categoria))), [all]);
  const q = text.trim().toLowerCase();
  const rows = sorted(
    all.filter(
      (e) =>
        (!category || e.categoria === category) &&
        (!q || [e.id, e.nome, e.isin, e.indice].some((x) => x.toLowerCase().includes(q))),
    ),
    order,
  );
  return (
    <div className="card">
      <h2>I {all.length || 100} ETF scelti</h2>
      <p className="small muted">
        Tutti comprabili dall&apos;Italia. Sono scelti per costo, dimensione e varieta&apos;, non per quanto hanno reso: non
        e&apos; un consiglio di acquisto.
      </p>
      <ErrorNote error={error} />
      {loading && !data ? <p className="muted">Caricamento...</p> : null}
      {data ? (
        <>
          <details>
            <summary>Come sono stati scelti</summary>
            <ul className="plain small">
              {data.criteri.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
          </details>
          <div className="toolbar">
            <label>
              Categoria{" "}
              <select value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="">tutte</option>
                {categories.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
            <label>
              Ordina per{" "}
              <select value={order} onChange={(e) => setOrder(e.target.value as Order)}>
                <option value="categoria">categoria</option>
                <option value="ter">costo piu&apos; basso</option>
                <option value="dimensione">dimensione</option>
              </select>
            </label>
            <input
              type="search"
              placeholder="Cerca nome, indice o ISIN"
              aria-label="Cerca un ETF nell'elenco"
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <span className="small muted">{rows.length} ETF</span>
          </div>
          <div style={{ overflowX: "auto" }}>
            <table className="small">
              <thead>
                <tr>
                  <th>ETF</th>
                  <th>Indice</th>
                  <th>Categoria</th>
                  <th style={{ textAlign: "right" }}>Costo annuo</th>
                  <th style={{ textAlign: "right" }}>Milioni di euro</th>
                  <th>Dividendi</th>
                  <th>Milano / Xetra</th>
                  <th>Dal</th>
                  <th>Prezzi salvati</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((e) => (
                  <tr key={e.id}>
                    <td>
                      {e.prezzi_al ? <Link href={`/titolo/${encodeURIComponent(e.id)}`}>{e.nome}</Link> : e.nome}
                      <div className="muted">
                        {e.id} ·{" "}
                        <a href={e.fonte} target="_blank" rel="noreferrer" title={`Dati della scheda al ${e.dati_al}`}>
                          {e.isin}
                        </a>
                      </div>
                    </td>
                    <td>
                      {e.indice}
                      {e.coperto_eur ? <div className="muted">cambio coperto in euro</div> : null}
                    </td>
                    <td>{e.categoria}</td>
                    <td style={{ textAlign: "right" }}>{pct(e.ter, 2)}</td>
                    <td style={{ textAlign: "right" }}>{num(e.dimensione_mln_eur, 0)}</td>
                    <td>{e.dividendi}</td>
                    <td>
                      {e.borsa_italiana ?? "-"} / {e.xetra ?? "-"}
                    </td>
                    <td>{e.dal.slice(0, 4)}</td>
                    <td>{e.prezzi_dal ? `${e.prezzi_dal} - ${e.prezzi_al}` : "da scaricare stanotte"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </div>
  );
}
