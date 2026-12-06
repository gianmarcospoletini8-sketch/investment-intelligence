"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import AnalystPanel from "@/components/AnalystPanel";
import ValuationView from "@/components/ValuationView";
import { MultiplesView } from "@/components/Views";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type Comparables, type Valuation } from "@/lib/api";

export default function Calcolo() {
  const id = Number(useParams<{ id: string }>().id);
  const run = useLoad(() => api.calcRun(id), [id]);
  const r = run.data;
  return (
    <>
      <h1>Calcolo n. {id}</h1>
      <ErrorNote error={run.error} />
      {r ? (
        <>
          <p className="muted small">
            {r.model_name} versione {r.model_version} · titolo{" "}
            {r.instrument ? <Link href={`/titolo/${encodeURIComponent(r.instrument)}`}>{r.instrument}</Link> : "n.d."} ·
            impronta degli input {r.input_hash.slice(0, 12)}
          </p>
          <div className="card">
            {r.model_name === "dcf_fcff" ? (
              <ValuationView v={{ ...(r.output as unknown as Valuation), calc_run_id: r.id }} />
            ) : r.model_name === "multiples" ? (
              <MultiplesView c={{ ...(r.output as unknown as Comparables), calc_run_id: r.id }} />
            ) : (
              <pre className="small">{JSON.stringify(r.output, null, 2)}</pre>
            )}
          </div>
          {r.model_name === "dcf_fcff" ? (
            <div className="card">
              <h2>Analista AI</h2>
              <AnalystPanel calcRunId={id} />
            </div>
          ) : null}
        </>
      ) : null}
    </>
  );
}
