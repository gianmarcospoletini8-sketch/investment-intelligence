"use client";

import { PaperOrderForm, PaperView } from "@/components/PaperView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";

export default function Simulato() {
  const p = useLoad(() => api.paper(), []);
  const wl = useLoad(() => api.watchlist(), []);
  const ids = (wl.data ?? []).map((w) => w.id);
  return (
    <>
      <h1>Portafoglio simulato</h1>
      <p className="muted">
        Un portafoglio finto da 10.000 EUR che parte dal primo ordine e va avanti con i prezzi reali. Ogni ordine si esegue
        all&apos;apertura della seduta successiva, con commissioni, spread e imposte sulle transazioni del backtest: non
        puo&apos; sbirciare il futuro. Confronto con il benchmark comprato lo stesso giorno.
      </p>
      <div className="card">
        <h2>Nuovo ordine</h2>
        {ids.length ? <PaperOrderForm ids={ids} onDone={p.reload} /> : null}
      </div>
      <div className="card">
        <ErrorNote error={p.error ?? wl.error} />
        {p.data ? <PaperView p={p.data} onChange={p.reload} /> : null}
      </div>
    </>
  );
}
