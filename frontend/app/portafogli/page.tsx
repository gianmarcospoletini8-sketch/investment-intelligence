"use client";

import Link from "next/link";
import { useState } from "react";
import PortfolioView from "@/components/PortfolioView";
import BrokerImportCard from "@/components/BrokerImportCard";
import LookThroughCard from "@/components/LookThroughCard";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type Portfolio } from "@/lib/api";
import { dateTime, num, pct } from "@/lib/format";

// Stesso contenuto di config/portafoglio_esempio.json.
const EXAMPLE = {
  nome: "bilanciato-tre-settori",
  dal: "2022-01-03",
  capitale_iniziale_eur: 10000,
  pesi: {
    AAPL: 0.08,
    MSFT: 0.08,
    NVDA: 0.07,
    ASML: 0.07,
    XOM: 0.08,
    CVX: 0.07,
    ENI: 0.08,
    TTE: 0.07,
    KO: 0.08,
    PG: 0.08,
    PEP: 0.07,
    COST: 0.07,
  },
  ribilanciamento: "trimestrale",
  soglia_scostamento: 0.05,
  benchmark: { SPY: 0.6, EXSA: 0.4 },
  esecuzione: "apertura",
  tasse_plusvalenze: true,
  confidenza_minima: 0.35,
};

export default function Portafogli() {
  const past = useLoad(() => api.portfolios(), []);
  const [text, setText] = useState(JSON.stringify(EXAMPLE, null, 2));
  const [asOf, setAsOf] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Portfolio | null>(null);

  const launch = async () => {
    let spec: unknown;
    try {
      spec = JSON.parse(text);
    } catch {
      setError("Il testo non e' un JSON valido.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setResult(await api.runPortfolio(spec, asOf || undefined));
      past.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h1>Portafogli</h1>
      <p className="muted">
        Portafogli modello ricostruiti giorno per giorno in euro, con i soli dati noti a ogni data: ordini alla seduta
        successiva, costi, imposte, dividendi e cambi BCE. Le posizioni reali si possono leggere dal file del broker (qui sotto).
      </p>
      <BrokerImportCard onUse={(spec) => setText(JSON.stringify(spec, null, 2))} />
      <LookThroughCard />
      <div className="card">
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={18}
          spellCheck={false}
          style={{ width: "100%", fontFamily: "ui-monospace, monospace", fontSize: 13 }}
        />
        <p className="small">
          <label>
            Dati noti al (vuoto = oggi):{" "}
            <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
          </label>{" "}
          <button onClick={launch} disabled={busy}>
            {busy ? "Calcolo in corso..." : "Ricostruisci il portafoglio"}
          </button>
        </p>
        <ErrorNote error={error} />
        <details className="small">
          <summary>Come si scrive</summary>
          <ul className="plain">
            <li>
              <code>pesi</code>: quota del patrimonio per titolo (0,08 = 8%); la somma puo' essere al massimo 1, il resto
              resta in liquidita'. In alternativa <code>quantita</code>: numero di azioni comprate alla prima seduta.
            </li>
            <li>
              <code>ribilanciamento</code>: &quot;nessuno&quot;, &quot;settimanale&quot;, &quot;mensile&quot; o
              &quot;trimestrale&quot;. Si opera solo se un peso si discosta dall&apos;obiettivo di oltre{" "}
              <code>soglia_scostamento</code> (0,05 = 5 punti).
            </li>
            <li>
              <code>benchmark</code>: pesi di confronto (es. 60% SPY e 40% EXSA), con le stesse regole e costi.
            </li>
            <li>
              <code>tasse_plusvalenze</code>: 26% su plusvalenze e dividendi, con compensazione delle minusvalenze.
            </li>
          </ul>
        </details>
      </div>
      {result ? (
        <div className="card">
          <h2>
            <Link href={`/portafogli/${result.calc_run_id}`}>Portafoglio n. {result.calc_run_id}</Link>: {result.name}
          </h2>
          <PortfolioView p={result} />
        </div>
      ) : null}
      <div className="card">
        <h2>Portafogli ricostruiti</h2>
        <ul className="plain small">
          {(past.data ?? []).map((r) => (
            <li key={r.id}>
              <Link href={`/portafogli/${r.id}`}>n. {r.id}</Link> · {r.nome} · {dateTime(r.eseguito_il)} · dati al{" "}
              {r.as_of?.slice(0, 10)} · {num(r.valore_finale_eur, 0)} EUR · {pct(r.rendimento_annuo)} l&apos;anno
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
