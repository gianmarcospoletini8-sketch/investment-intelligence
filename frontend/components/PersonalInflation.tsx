"use client";

import { useEffect, useState } from "react";
import { AXIS, SERIES_1 } from "@/components/Plot";
import TimeChart from "@/components/TimeChart";
import { ErrorNote, Tile } from "@/components/bits";
import { api, type PersonalInflation as Result } from "@/lib/api";
import { pct } from "@/lib/format";

const KEY = "iip-inflazione-personale";

function p(x: number | null | undefined): string {
  return x == null ? "-" : pct(x);
}

/** Inflazione personale (ADR 0079). I pesi restano solo in questo browser. */
export default function PersonalInflation() {
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [res, setRes] = useState<Result | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const run = (w: Record<string, number>) => {
    setErr(null);
    window.localStorage.setItem(KEY, JSON.stringify(w));
    api
      .goalsInflation(w)
      .then(setRes)
      .catch((e: Error) => setErr(e.message));
  };
  useEffect(() => {
    let saved: Record<string, number> = {};
    try {
      saved = JSON.parse(window.localStorage.getItem(KEY) ?? "{}") as Record<
        string,
        number
      >;
    } catch {
      /* pesi illeggibili: si riparte da zero */
    }
    setWeights(saved);
    run(saved);
  }, []);
  const total = Object.values(weights).reduce((a, b) => a + (b || 0), 0);
  return (
    <div className="card">
      <h2>La tua inflazione</h2>
      <p className="small muted">
        Indica quanto spendi al mese in ogni capitolo (in euro o in percentuale,
        conta solo la proporzione) e premi Calcola. I dati restano solo in
        questo browser.
      </p>
      <ErrorNote error={err} />
      {res?.capitoli ? (
        <div style={{ overflowX: "auto" }}>
          <table className="small">
            <thead>
              <tr>
                <th>Capitolo</th>
                <th className="num">La tua spesa</th>
                <th className="num">Prezzi in 12 mesi</th>
                <th className="num">Contributo</th>
              </tr>
            </thead>
            <tbody>
              {res.capitoli.map((c) => (
                <tr key={c.capitolo}>
                  <td>{c.nome}</td>
                  <td className="num">
                    <input
                      type="number"
                      min={0}
                      style={{ width: "6em" }}
                      value={weights[c.capitolo] ?? ""}
                      onChange={(e) =>
                        setWeights({
                          ...weights,
                          [c.capitolo]: Number(e.target.value),
                        })
                      }
                    />
                  </td>
                  <td className="num">{p(c.variazione_12m)}</td>
                  <td className="num">{c.peso ? p(c.contributo) : "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <div className="actions">
        <button onClick={() => run(weights)} disabled={total <= 0}>
          Calcola
        </button>
      </div>
      {res?.stato === "non_valutabile" ? (
        <p className="muted">Non disponibile: {res.motivo}.</p>
      ) : null}
      {res && res.stato !== "non_valutabile" ? (
        <div className="tiles">
          <Tile
            k={`Inflazione ufficiale, 12 mesi a ${res.mese}`}
            v={p(res.ufficiale_12m)}
          />
          {res.stato === "ok" ? (
            <>
              <Tile
                k="La tua inflazione, 12 mesi"
                v={p(res.personale_12m)}
                sub={`differenza ${p(res.differenza_12m)}`}
              />
              <Tile
                k={`Cumulata dal ${res.dal ?? "-"}`}
                v={p(res.cumulata_personale)}
                sub={`ufficiale ${p(res.cumulata_ufficiale)}`}
              />
            </>
          ) : null}
        </div>
      ) : null}
      {res?.serie?.length ? (
        <TimeChart
          data={[
            {
              x: res.serie.map((r) => r.mese),
              y: res.serie.map((r) => (r.personale - 1) * 100),
              type: "scatter",
              mode: "lines",
              line: { color: SERIES_1 },
              name: "La tua",
            },
            {
              x: res.serie.map((r) => r.mese),
              y: res.serie.map((r) => (r.ufficiale - 1) * 100),
              type: "scatter",
              mode: "lines",
              line: { color: "#f47230" },
              name: "Ufficiale",
            },
          ]}
          layout={{
            xaxis: AXIS,
            yaxis: { ...AXIS, title: { text: "% cumulata" } },
          }}
        />
      ) : null}
      {res ? <p className="small muted">{res.nota}</p> : null}
    </div>
  );
}
