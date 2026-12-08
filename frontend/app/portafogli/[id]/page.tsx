"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import PortfolioView from "@/components/PortfolioView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";

export default function PortfolioPage() {
  const id = Number(useParams<{ id: string }>().id);
  const run = useLoad(() => api.portfolio(id), [id]);
  return (
    <>
      <p className="small">
        <Link href="/portafogli">Nuovo portafoglio</Link>
      </p>
      <h1>
        Portafoglio n. {id}
        {run.data ? `: ${run.data.name}` : ""}
      </h1>
      <ErrorNote error={run.error} />
      {run.data ? (
        <div className="card">
          <PortfolioView p={run.data} />
        </div>
      ) : null}
    </>
  );
}
