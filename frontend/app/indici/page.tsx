"use client";

// Costituenti dell'S&P 500 con ingressi e uscite (ADR 0133).

import Link from "next/link";
import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { pct } from "@/lib/format";

export default function IndexPage() {
  const [years, setYears] = useState(5);
  const [filter, setFilter] = useState("");
  const d = useLoad(() => api.sp500(years), [years]);
  const v = d.data;
  const f = filter.trim().toLowerCase();
  const rows = (v?.membri ?? []).filter(
    (m) =>
      !f ||
      m.ticker.toLowerCase().includes(f) ||
      (m.nome ?? "").toLowerCase().includes(f),
  );
  return (
    <>
      <h1>Indici: S&amp;P 500</h1>
      <p className="muted">
        Chi c&apos;è oggi nell&apos;indice, da quando, e chi è entrato o uscito
        negli ultimi anni. Utile per capire quanto cambia un indice nel tempo:
        chi studia solo i titoli di oggi dimentica quelli usciti.
      </p>
      <ErrorNote error={d.error} />
      {v ? (
        <>
          <div className="tiles">
            <div className="card">
              <div className="small muted">Membri al {v.al}</div>
              <strong>{v.numero}</strong>
            </div>
            <div className="card">
              <div className="small muted">
                Ancora dentro dopo {v.ricambio.anni} anni
              </div>
              <strong>
                {v.ricambio.ancora_dentro} su {v.ricambio.membri_allora} (
                {pct(v.ricambio.quota, 0)})
              </strong>
            </div>
          </div>
          {v.file_aggiornato_al ? (
            <p className="small muted">
              Il file dei membri arriva al {v.file_aggiornato_al}: i cambi
              successivi non sono inclusi.
            </p>
          ) : null}
          <section className="card">
            <h2>Composizione</h2>
            <input
              className="search"
              placeholder="Filtra per ticker o nome"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
            <table>
              <thead>
                <tr>
                  <th>Ticker</th>
                  <th>Nome</th>
                  <th>Nell&apos;indice dal</th>
                  <th>Anni</th>
                  <th>Nella watchlist</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((m) => (
                  <tr key={m.ticker}>
                    <td>
                      <Link href={`/titolo/${encodeURIComponent(m.id)}`}>
                        {m.ticker}
                      </Link>
                    </td>
                    <td className="small">{m.nome ?? "-"}</td>
                    <td>{m.dal}</td>
                    <td>{m.anni}</td>
                    <td>{m.in_watchlist ? "sì" : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section className="card">
            <h2>Ingressi e uscite</h2>
            <label className="small">
              Ultimi{" "}
              <select
                value={years}
                onChange={(e) => setYears(Number(e.target.value))}
              >
                {[1, 3, 5, 10, 20].map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </select>{" "}
              anni: {v.cambi.length} cambi
            </label>
            <table>
              <thead>
                <tr>
                  <th>Data</th>
                  <th>Ticker</th>
                  <th>Evento</th>
                </tr>
              </thead>
              <tbody>
                {v.cambi.map((c) => (
                  <tr key={`${c.data}-${c.ticker}-${c.evento}`}>
                    <td>{c.data}</td>
                    <td>{c.ticker}</td>
                    <td>{c.evento}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <p className="small muted">{v.fonte}</p>
        </>
      ) : !d.error ? (
        <p className="muted small">Caricamento...</p>
      ) : null}
    </>
  );
}
