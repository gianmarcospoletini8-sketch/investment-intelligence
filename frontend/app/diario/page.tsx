"use client";

import { useEffect, useState } from "react";
import { JournalPatternsView } from "@/components/JournalPatterns";
import { JournalWaits } from "@/components/JournalWaits";
import QuarterReviewView from "@/components/QuarterReview";
import { JournalForm, JournalList } from "@/components/PaperView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";

export default function Diario() {
  const j = useLoad(() => api.journal(), []);
  const wl = useLoad(() => api.watchlist(), []);
  const pat = useLoad(() => api.journalPatterns(), []);
  const ids = (wl.data ?? []).map((w) => w.id);
  const [from, setFrom] = useState<{ titolo?: string; checklist?: number } | null>(null);
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const c = Number(q.get("checklist"));
    setFrom({ titolo: q.get("titolo") ?? undefined, checklist: Number.isFinite(c) && c > 0 ? c : undefined });
  }, []);
  const due = j.data?.da_rivedere ?? [];
  const waits = j.data?.in_attesa ?? [];
  const ready = waits.filter((w) => w.esito === "aperta" && w.pronto);
  const broken = (j.data?.decisioni ?? []).filter((d) => (d.condizioni ?? []).some((c) => c.status === "rotta"));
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
      {broken.length ? (
        <div className="notice">
          <strong>Tesi rotte:</strong> {broken.map((d) => `${d.titolo} (n. ${d.id})`).join(", ")}. Una condizione che avevi
          scritto non regge piu&apos;: rileggi la decisione.
        </div>
      ) : null}
      {ready.length ? (
        <div className="notice">
          <strong>Periodo di riflessione finito:</strong> {ready.map((w) => w.titolo).join(", ")}. Conferma
          l&apos;acquisto o lascialo perdere qui sotto.
        </div>
      ) : null}
      <div className="card">
        <h2>Nuova decisione</h2>
        {ids.length && from ? (
          <JournalForm
            ids={ids}
            initial={from.titolo}
            checklistId={from.checklist}
            metrics={j.data?.metriche_tesi}
            onDone={j.reload}
          />
        ) : null}
      </div>
      <div className="card">
        <h2>Acquisti in riflessione</h2>
        <p className="small muted">
          Un &quot;compro&quot; quando la scheda non dice di comprare resta in attesa per 48 ore prima di diventare una
          decisione (e un acquisto simulato). Serve a non comprare d&apos;impulso.
        </p>
        <JournalWaits waits={waits} onChange={j.reload} />
      </div>
      <div className="card">
        <h2>Bilancio del trimestre</h2>
        <QuarterReviewView />
      </div>
      <div className="card">
        <h2>Errori ricorrenti</h2>
        <ErrorNote error={pat.error} />
        {pat.data ? <JournalPatternsView p={pat.data} /> : null}
      </div>
      <div className="card">
        <ErrorNote error={j.error ?? wl.error} />
        {j.data ? <JournalList j={j.data} onChange={j.reload} /> : null}
        <p className="small muted">{j.data?.avvertenza}</p>
      </div>
    </>
  );
}
