"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";
import { dateTime, num, pct } from "@/lib/format";

// Stesso contenuto di config/backtest_esempio.json.
const EXAMPLE = {
  nome: "momentum-watchlist",
  strategia: "momentum",
  parametri: { salta_mesi: 1 },
  griglia: { lookback_mesi: [6, 12], numero_titoli: [2, 3] },
  benchmark: "SPY",
  dal: "2022-01-03",
  ribilanciamento: "mensile",
  esecuzione: "apertura",
  capitale_iniziale_eur: 10000,
  tasse_plusvalenze: true,
  rendimento_uscita: -0.3,
  walk_forward: { mesi_stima: 24, mesi_prova: 6 },
  cassaforte: 0.2,
};

export default function Backtests() {
  const router = useRouter();
  const runs = useLoad(() => api.backtests(), []);
  const strategies = useLoad(() => api.strategies(), []);
  const [text, setText] = useState(JSON.stringify(EXAMPLE, null, 2));
  const [vault, setVault] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
      const res = await api.runBacktest(spec, vault);
      router.push(`/backtest/${res.calc_run_id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h1>Backtest</h1>
      <p className="muted">
        Una strategia provata sul passato con i soli dati noti a ogni data, costi e imposte realistici, e il conto delle
        prove fatte. Ogni esecuzione resta registrata.
      </p>
      <div className="card">
        <h2>Nuovo backtest</h2>
        <p className="small muted">
          Strategie disponibili:{" "}
          {(strategies.data ?? []).map((s) => (
            <span key={s.nome} title={s.descrizione}>
              <code>{s.nome}</code>{" "}
            </span>
          ))}
          . Ogni valore nella &quot;griglia&quot; e&apos; una prova in piu&apos;: abbassa lo Sharpe deflazionato.
        </p>
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={18}
          spellCheck={false}
          style={{ width: "100%", fontFamily: "ui-monospace, monospace", fontSize: 13 }}
        />
        <p className="small">
          <label>
            <input type="checkbox" checked={vault} onChange={(e) => setVault(e.target.checked)} /> Apri la cassaforte
            (prova finale sull&apos;ultimo periodo: da fare una sola volta, a strategia decisa)
          </label>
        </p>
        <button onClick={launch} disabled={busy}>
          {busy ? "Calcolo in corso..." : "Esegui il backtest"}
        </button>
        <ErrorNote error={error} />
      </div>
      <ErrorNote error={runs.error} />
      <div className="card">
        <h2>Backtest eseguiti</h2>
        <table>
          <thead>
            <tr>
              <th>N.</th>
              <th>Nome</th>
              <th>Strategia</th>
              <th>Prove</th>
              <th>Sharpe sviluppo</th>
              <th>Sharpe deflazionato</th>
              <th>Cassaforte</th>
              <th>Eseguito</th>
            </tr>
          </thead>
          <tbody>
            {(runs.data ?? []).map((r) => (
              <tr key={r.id}>
                <td>
                  <Link href={`/backtest/${r.id}`}>{r.id}</Link>
                </td>
                <td>{r.nome}</td>
                <td>{r.strategia}</td>
                <td>{r.configurazioni}</td>
                <td>{num(r.sharpe_sviluppo, 2)}</td>
                <td>{pct(r.sharpe_deflazionato, 0)}</td>
                <td>{r.cassaforte_aperta ? "aperta" : "chiusa"}</td>
                <td>{dateTime(r.eseguito_il)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
