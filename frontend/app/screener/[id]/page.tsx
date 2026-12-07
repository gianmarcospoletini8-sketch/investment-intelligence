"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import ScreenView from "@/components/ScreenView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";

export default function ScreenPage() {
  const id = Number(useParams<{ id: string }>().id);
  const run = useLoad(() => api.screen(id), [id]);
  return (
    <>
      <p className="small">
        <Link href="/screener">Nuovo screen</Link>
      </p>
      <h1>
        Screen n. {id}
        {run.data ? `: ${run.data.name}` : ""}
      </h1>
      <ErrorNote error={run.error} />
      {run.data ? (
        <div className="card">
          <ScreenView s={run.data} />
        </div>
      ) : null}
    </>
  );
}
