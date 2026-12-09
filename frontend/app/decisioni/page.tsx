"use client";

import { useState } from "react";
import { DecisionTable } from "@/components/DecisionView";
import { AlertList } from "@/components/OperationalView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { dateTime } from "@/lib/format";

export default function Decisioni() {
  const list = useLoad(() => api.decisions(), []);
  const alerts = useLoad(() => api.alerts(30), []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const recompute = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.runDecisions();
      list.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const cards = list.data?.schede ?? [];
  return (
    <>
      <h1>Decisioni</h1>
      <p className="muted">
        Una scheda per titolo: qualita&apos; dell&apos;azienda, prezzo e rischio rispetto al settore, zona di prezzo rispetto
        agli scenari Bear, Base e Bull, prezzo di ingresso e confidenza. Le schede si aggiornano ogni notte dopo i dati; i
        titoli in zona di ingresso sono in alto.
      </p>
      <div className="card">
        <div className="actions" style={{ marginBottom: 12 }}>
          <button onClick={recompute} disabled={busy}>
            {busy ? "Calcolo in corso (circa un minuto)..." : "Ricalcola ora"}
          </button>
          <span className="small muted">
            Ultimo calcolo: {list.data?.ultimo_calcolo ? dateTime(list.data.ultimo_calcolo) : "nessuno"}. Ogni ricalcolo
            salva solo le schede cambiate.
          </span>
        </div>
        <ErrorNote error={error ?? list.error} />
        {cards.length ? (
          <DecisionTable cards={cards} />
        ) : !list.loading ? (
          <p className="muted small">Nessuna scheda ancora: premi &quot;Ricalcola ora&quot; o attendi l&apos;aggiornamento notturno.</p>
        ) : null}
        <p className="small muted">
          Distanza = quanto il prezzo e&apos; sopra (+) o sotto (-) il prezzo di ingresso. Qualita&apos;, Prezzo e Rischio:
          0-100, 50 = nella media del settore; per il rischio un punteggio alto vuol dire rischio basso. Apri un titolo per la
          scheda completa e lo storico.
        </p>
        <p className="small muted">{list.data?.avvertenza}</p>
      </div>
      <div className="card">
        <h2>Avvisi recenti</h2>
        <p className="small muted">
          Ogni notte, dopo le schede: ingresso o uscita dalla zona di ingresso, prezzo sotto il tuo prezzo di ingresso,
          giudizio cambiato, valore Base mosso di oltre il 10%, correlazioni cambiate. Arrivano in un solo messaggio
          Telegram; lo stesso avviso non si ripete per 7 giorni.
        </p>
        <ErrorNote error={alerts.error} />
        {alerts.data ? <AlertList items={alerts.data.avvisi} /> : null}
      </div>
    </>
  );
}
