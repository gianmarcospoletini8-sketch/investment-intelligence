"use client";

import { useEffect, useState } from "react";
import { JournalForm, JournalList } from "@/components/PaperView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";

export default function Diario() {
  const j = useLoad(() => api.journal(), []);
  const wl = useLoad(() => api.watchlist(), []);
  const ids = (wl.data ?? []).map((w) => w.id);
  const [from, setFrom] = useState<{ titolo?: string; checklist?: number } | null>(null);
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const c = Number(q.get("checklist"));
    setFrom({ titolo: q.get("titolo") ?? undefined, checklist: Number.isFinite(c) && c > 0 ? c : undefined });
  }, []);
  const due = j.data?.da_rivedere ?? [];
  return (
    <>
      <h1>Diario delle decisioni</h1>
      <p className="muted">
        Ogni decisione, anche &quot;non compro&quot;, con il perche&apos; e cosa ti farebbe cambiare idea. A 3, 6 e 12 mesi la
        piattaforma confronta il titolo con il benchmark e ti chiede una revisione. Le voci non si modificano: si
        aggiungono correzioni datate.
      </p>
      {due.length ? (
        <div className="notice">
          <strong>Da rivedere:</strong> {due.map((d) => `${d.titolo} (n. ${d.id}, ${d.mesi} mesi)`).join(", ")}
        </div>
      ) : null}
      <div className="card">
        <h2>Nuova decisione</h2>
        {ids.length && from ? (
          <JournalForm ids={ids} initial={from.titolo} checklistId={from.checklist} onDone={j.reload} />
        ) : null}
      </div>
      <div className="card">
        <ErrorNote error={j.error ?? wl.error} />
        {j.data ? <JournalList j={j.data} onChange={j.reload} /> : null}
        <p className="small muted">{j.data?.avvertenza}</p>
      </div>
    </>
  );
}
