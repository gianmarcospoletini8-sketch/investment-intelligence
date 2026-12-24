"use client";

import { useEffect, useState } from "react";
import BreadthCard from "@/components/BreadthCard";
import EarningsSeasonCard from "@/components/EarningsSeasonCard";
import LiquidityCard from "@/components/LiquidityCard";
import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import RecessionCard from "@/components/RecessionCard";
import RiskPremiumCard from "@/components/RiskPremiumCard";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api, type CrashPlanView, type RegimeMonth, type Regimes } from "@/lib/api";
import { dateTime, num, pct } from "@/lib/format";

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

function CrashPlanCard() {
  const v = useLoad<CrashPlanView>(() => api.crashPlan(), []);
  const [index, setIndex] = useState("VWRL");
  const [texts, setTexts] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const data = v.data;
  useEffect(() => {
    if (!data) return;
    setIndex(data.piano.index);
    setTexts(Object.fromEntries(data.piano.steps.map((s) => [String(s.drop), s.plan])));
  }, [data]);
  const levels = data?.livelli_suggeriti ?? [0.2, 0.3, 0.4];
  const save = () => {
    setErr(null);
    const steps = levels
      .map((d) => ({ drop: d, plan: (texts[String(d)] ?? "").trim() }))
      .filter((s) => s.plan);
    api
      .saveCrashPlan({ index, steps })
      .then((p) => {
        setSaved(p.written_at ?? null);
        v.reload();
      })
      .catch((e: Error) => setErr(e.message));
  };
  return (
    <div className="card">
      <h2>Il tuo piano per i crolli</h2>
      <p className="small muted">
        Scrivi oggi, a mente fredda, cosa farai se il mercato scende. Quando l&apos;indice scende oltre una soglia dal
        massimo degli ultimi 12 mesi, l&apos;avviso su Telegram ti rimanda queste parole.
      </p>
      <ErrorNote error={v.error ?? err} />
      {data?.stato ? (
        <p>
          {data.stato.indice} oggi e&apos; a <strong>{pct(data.stato.calo, 1)}</strong> dal massimo del {data.stato.massimo}
          {data.scattati.length ? ` · soglie superate: ${data.scattati.map((d) => `-${pct(d, 0)}`).join(", ")}` : ""}.
        </p>
      ) : data?.motivo ? (
        <p className="muted small">{data.motivo}</p>
      ) : null}
      <p>
        Indice di riferimento <input value={index} onChange={(e) => setIndex(e.target.value.toUpperCase())} size={8} />
      </p>
      {levels.map((d) => (
        <label key={d} className="field">
          Se scende del {pct(d, 0)}:
          <textarea
            rows={2}
            style={{ width: "100%" }}
            value={texts[String(d)] ?? ""}
            onChange={(e) => setTexts({ ...texts, [String(d)]: e.target.value })}
          />
        </label>
      ))}
      <button onClick={save}>Salva il piano</button>
      {saved || data?.piano.written_at ? (
        <span className="small muted"> Scritto il {dateTime(saved ?? data?.piano.written_at ?? null)}.</span>
      ) : null}
    </div>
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
            <h2>Salute del mercato</h2>
            <BreadthCard />
          </div>
          <div className="card">
            <h2>Premio al rischio implicito</h2>
            <RiskPremiumCard />
          </div>
          <div className="card">
            <h2>Probabilità di recessione negli USA</h2>
            <RecessionCard />
          </div>
          <div className="card">
            <h2>Stagione delle trimestrali</h2>
            <EarningsSeasonCard />
          </div>
          <div className="card">
            <h2>Liquidità delle banche centrali</h2>
            <LiquidityCard />
          </div>
          <div className="card">
            <h2>Rendimento del mese successivo, per fase</h2>
            <p className="seg">
              {Object.entries(LENSES).map(([k, v]) => (
                <button key={k} aria-pressed={k === lens} onClick={() => setLens(k)}>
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
              <TimeChart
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
          <CrashPlanCard />
          <div className="card small muted">
            Fonti: {Object.values(data.fonti).join("; ")}. Modello {data.versione_modello}.
          </div>
        </>
      ) : null}
    </>
  );
}
