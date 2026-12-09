"use client";

import { OperationalTable, RulesNote } from "@/components/OperationalView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";

export default function Operativa() {
  const table = useLoad(() => api.operational(), []);
  const rows = table.data?.titoli ?? [];
  return (
    <>
      <h1>Watchlist operativa</h1>
      <p className="muted">
        Per ogni titolo: il prezzo di ingresso calcolato dalla scheda, il tuo (se lo scrivi), quanto manca al prezzo che
        vale e quanto comprare con le tue regole di rischio. In alto i titoli piu&apos; vicini al prezzo di ingresso.
        Prezzi nella valuta di quotazione, importi in euro.
      </p>
      <div className="card">
        <ErrorNote error={table.error} />
        {rows.length ? (
          <OperationalTable rows={rows} onChange={table.reload} />
        ) : !table.loading ? (
          <p className="muted small">Nessuna scheda ancora: ricalcola le schede nella pagina Decisioni.</p>
        ) : null}
        <p className="small muted">
          Distanza = prezzo / ingresso - 1: negativa (in grassetto) vuol dire prezzo sotto l&apos;ingresso. Se scrivi un
          tuo prezzo di ingresso vale il tuo; quello calcolato resta visibile.
        </p>
        {table.data ? <RulesNote r={table.data.regole} /> : null}
        <p className="small muted">{table.data?.avvertenza}</p>
      </div>
    </>
  );
}
