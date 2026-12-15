"use client";

import { useState } from "react";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api, type RegimeMonth, type Regimes } from "@/lib/api";
import { num, pct } from "@/lib/format";

const LENSES: Record<string, string> = {
  phase: "Ciclo economico",
  stress: "Tensione",
  valuation: "Valutazione",
};

function Current({ r }: { r: RegimeMonth }) {
  return (
    <div className="tiles">
      <Tile
        k="Ciclo economico"
        v={r.phase ?? "n.d."}
        sub={`CFNAI ${num(r.cfnai)} (3 mesi ${num(r.cfnai_change_3m)})${r.recession_signal ? ", segnale di recessione" : ""}`}
      />
      <Tile
        k="Tensione"
        v={r.stress ?? "n.d."}
        sub={`VIX ${num(r.vix, 1)} (percentile ${pct(r.vix_pct, 0)}), spread ${num(r.credit_spread)} (percentile ${pct(r.credit_pct, 0)})`}
      />
      <Tile k="Valutazione" v={r.valuation ?? "n.d."} sub={`CAPE ${num(r.cape, 1)} (percentile ${pct(r.cape_pct, 0)})`} />
    </div>
  );
}

function ByLens({ data, lens }: { data: Regimes; lens: string }) {
  const labels = data.etichette[lens] ?? [];
  const rows = Object.entries(data.per_fase[lens] ?? {});
  if (!rows.length) return <p className="muted small">Nessun rendimento disponibile.</p>;
  return (
    <table>
      <thead>
        <tr>
          <th>Strumento</th>
          {labels.map((l) => (
            <th key={l}>{l}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([inst, by]) => (
          <tr key={inst}>
            <td>
              {inst}
              <div className="small muted">{data.strumenti[inst]}</div>
            </td>
            {labels.map((l) => {
              const s = by[l];
              return (
                <td key={l}>
                  {s ? (
                    <>
                      {pct(s.media)} al mese
                      <div className="small muted">
                        positivi {pct(s.positivi, 0)}, {s.mesi} mesi{s.mesi < 24 ? " (pochi)" : ""}
                      </div>
                    </>
                  ) : (
                    <span className="muted">-</span>
                  )}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function RegimiPage() {
  const { data, error, loading } = useLoad(() => api.regimes(), []);
  const [lens, setLens] = useState("phase");
  const recent = data ? data.storico.slice(-24).reverse() : [];
  const cape = data ? data.storico.filter((r) => r.cape !== null) : [];
  return (
    <>
      <h1>Regimi di mercato</h1>
      <p className="muted">
        In che fase siamo, descritta con tre lenti e con i soli dati noti alla fine di ogni mese, e come si sono
        comportati gli strumenti della watchlist nel mese successivo in fasi simili.
      </p>
      <ErrorNote error={error} />
      {loading ? <p className="muted">Caricamento...</p> : null}
      {data ? (
        <>
          {data.dati_mancanti.length ? (
            <div className="notice">
              Dati mancanti: {data.dati_mancanti.join("; ")}. Arrivano con l&apos;aggiornamento notturno.
            </div>
          ) : null}
          <div className="card">
            <h2>Adesso {data.attuale ? `(${data.attuale.month})` : ""}</h2>
            {data.attuale ? <Current r={data.attuale} /> : <p className="muted">Nessuna fase calcolabile.</p>}
          </div>
          <div className="card">
            <h2>Rendimento del mese successivo, per fase</h2>
            <p className="seg">
              {Object.entries(LENSES).map(([k, v]) => (
                <button key={k} className={k === lens ? undefined : "secondary"} onClick={() => setLens(k)}>
                  {v}
                </button>
              ))}
            </p>
            <ByLens data={data} lens={lens} />
            <p className="small muted">{data.avvertenza}</p>
          </div>
          {cape.length ? (
            <div className="card">
              <h2>CAPE nel tempo</h2>
              <Chart
                data={[
                  {
                    x: cape.map((r) => r.month),
                    y: cape.map((r) => r.cape),
                    type: "scatter",
                    mode: "lines",
                    line: { color: SERIES_1 },
                    name: "CAPE",
                  },
                ]}
                layout={{ xaxis: AXIS, yaxis: { ...AXIS, title: { text: "CAPE" } }, showlegend: false }}
              />
            </div>
          ) : null}
          <div className="card">
            <h2>Ultimi 24 mesi</h2>
            <table>
              <thead>
                <tr>
                  <th>Mese</th>
                  <th>Ciclo</th>
                  <th>Tensione</th>
                  <th>Valutazione</th>
                  <th>CFNAI</th>
                  <th>VIX</th>
                  <th>CAPE</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((r) => (
                  <tr key={r.month}>
                    <td>{r.month}</td>
                    <td>{r.phase ?? "-"}</td>
                    <td>{r.stress ?? "-"}</td>
                    <td>{r.valuation ?? "-"}</td>
                    <td>{num(r.cfnai)}</td>
                    <td>{num(r.vix, 1)}</td>
                    <td>{num(r.cape, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="card small muted">
            Fonti: {Object.values(data.fonti).join("; ")}. Modello {data.versione_modello}.
          </div>
        </>
      ) : null}
    </>
  );
}
