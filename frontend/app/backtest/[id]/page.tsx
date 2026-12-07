"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import BacktestView from "@/components/BacktestView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";

export default function BacktestPage() {
  const id = Number(useParams<{ id: string }>().id);
  const run = useLoad(() => api.backtest(id), [id]);
  return (
    <>
      <p className="small">
        <Link href="/backtest">Tutti i backtest</Link>
      </p>
      <h1>
        Backtest n. {id}
        {run.data ? `: ${run.data.name}` : ""}
      </h1>
      <ErrorNote error={run.error} />
      {run.loading && !run.data ? <p className="muted">Caricamento...</p> : null}
      {run.data ? (
        <div className="card">
          <BacktestView b={run.data} />
        </div>
      ) : null}
    </>
  );
}
