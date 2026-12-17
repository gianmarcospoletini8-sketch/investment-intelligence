"use client";

import Link from "next/link";
import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type ScenarioAnswer, type ScenarioImpact, type ScenarioShocks } from "@/lib/api";
import { num, pct } from "@/lib/format";

const FIELDS: { key: keyof ScenarioShocks; label: string; unit: string }[] = [
  { key: "mercato_pct", label: "Borse", unit: "%" },
  { key: "tassi_pb", label: "Tassi a 10 anni", unit: "punti base" },
  { key: "petrolio_pct", label: "Petrolio (Brent)", unit: "%" },
  { key: "dollaro_pct", label: "Dollaro contro l'euro", unit: "%" },
];

const EMPTY: ScenarioShocks = { mercato_pct: null, tassi_pb: null, petrolio_pct: null, dollaro_pct: null };

function ImpactView({ r }: { r: ScenarioImpact }) {
  const rows = [...r.titoli].sort((a, b) => (a.move ?? 0) - (b.move ?? 0));
  return (
    <div>
      {r.portafoglio.movimento != null ? (
        <p>
          Portafoglio simulato: <strong>{pct(r.portafoglio.movimento, 1)}</strong> (± {pct(r.portafoglio.banda, 1)})
          {r.portafoglio.valore_eur != null
            ? `, circa ${num(r.portafoglio.movimento * r.portafoglio.valore_eur, 0)} € su ${num(r.portafoglio.valore_eur, 0)} €`
            : ""}
          .
        </p>
      ) : null}
      {r.limiti.length ? <p className="small">Valori tagliati: {r.limiti.join("; ")}.</p> : null}
      <table>
        <thead>
          <tr>
            <th>Titolo</th>
            <th>Movimento stimato</th>
            <th>± (2 errori standard)</th>
            <th>Peso nel simulato</th>
            <th>Note</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t) => (
            <tr key={t.instrument}>
              <td>
                <Link href={`/titolo/${encodeURIComponent(t.instrument)}`}>{t.instrument}</Link>
              </td>
              <td style={{ color: t.move == null ? undefined : t.move >= 0 ? "#2e7d32" : "#c62828" }}>
                {t.move == null ? "-" : pct(t.move, 1)}
              </td>
              <td>{t.band == null ? "-" : pct(t.band, 1)}</td>
              <td>{t.weight == null ? "-" : `${num(t.weight, 0)} €`}</td>
              <td className="small muted">
                {[
                  t.missing.length ? `senza stima per: ${t.missing.join(", ")}` : "",
                  t.weak.length ? `stime deboli: ${t.weak.join(", ")}` : "",
                ]
                  .filter(Boolean)
                  .join("; ")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">
        {r.note.join(" ")} {r.avvertenza}
      </p>
    </div>
  );
}

export default function Scenario() {
  const [testo, setTesto] = useState("");
  const [answer, setAnswer] = useState<ScenarioAnswer | null>(null);
  const [shocks, setShocks] = useState<ScenarioShocks>(EMPTY);
  const [impact, setImpact] = useState<ScenarioImpact | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const hist = useLoad(() => api.scenarioHistory(), []);

  const run = async (f: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await f();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const ask = (t: string) =>
    run(async () => {
      const a = await api.scenarioAsk(t);
      setAnswer(a);
      if (a.traduzione) {
        const { mercato_pct, tassi_pb, petrolio_pct, dollaro_pct } = a.traduzione;
        setShocks({ mercato_pct, tassi_pb, petrolio_pct, dollaro_pct });
      }
      setImpact(a.impatto ?? null);
      hist.reload();
    });

  const recompute = () =>
    run(async () => {
      setImpact(await api.scenarioImpact(shocks));
    });

  return (
    <>
      <h1>Scenario a parole</h1>
      <p className="muted">
        Descrivi uno scenario (&quot;petrolio a 150 dollari&quot;, &quot;la Fed alza i tassi di un punto&quot;). Claude lo
        traduce in variazioni di borse, tassi, petrolio e dollaro; la piattaforma calcola l&apos;effetto su ogni titolo con
        le sensibilità degli ultimi 3 anni. Puoi correggere i numeri e ricalcolare senza usare l&apos;AI.
      </p>
      <div className="card">
        <label className="field">
          Scenario
          <textarea rows={3} maxLength={600} value={testo} onChange={(e) => setTesto(e.target.value)} />
        </label>
        <button disabled={busy || testo.trim().length < 5} onClick={() => ask(testo)}>
          Traduci e calcola
        </button>
        <ErrorNote error={error} />
      </div>
      {answer?.traduzione ? (
        <div className="card">
          <h2>{answer.traduzione.titolo}</h2>
          <ul className="small">
            {answer.traduzione.ipotesi.map((h) => (
              <li key={h}>{h}</li>
            ))}
          </ul>
          {answer.traduzione.non_traducibile.length ? (
            <p className="small">Non coperto dalle quattro variabili: {answer.traduzione.non_traducibile.join("; ")}.</p>
          ) : null}
          <p className="small muted">
            {answer.riusato ? "Traduzione già fatta in passato: nessuna nuova chiamata." : `Costo: ${answer.costo_usd.toFixed(4)} $.`}{" "}
            Modello {answer.modello}.
          </p>
        </div>
      ) : answer ? (
        <div className="notice">Claude non ha tradotto lo scenario ({answer.stato}{answer.nota ? `: ${answer.nota}` : ""}).</div>
      ) : null}
      <div className="card">
        <h2>Shock</h2>
        <div className="actions">
          {FIELDS.map((f) => (
            <label className="field" key={f.key}>
              {f.label} ({f.unit})
              <input
                inputMode="decimal"
                value={shocks[f.key] ?? ""}
                onChange={(e) => {
                  const v = e.target.value.replace(",", ".");
                  setShocks({ ...shocks, [f.key]: v === "" || v === "-" ? null : Number(v) });
                }}
              />
            </label>
          ))}
        </div>
        <button disabled={busy} onClick={recompute}>
          Ricalcola senza AI
        </button>
      </div>
      {impact ? (
        <div className="card">
          <h2>Effetto stimato</h2>
          <ImpactView r={impact} />
        </div>
      ) : null}
      <div className="card">
        <h2>Scenari già provati</h2>
        <ErrorNote error={hist.error} />
        <ul className="small">
          {(hist.data ?? []).map((h) => (
            <li key={h.id}>
              <button className="link" disabled={busy} onClick={() => { setTesto(h.testo); ask(h.testo); }}>
                {h.traduzione?.titolo ?? h.testo}
              </button>{" "}
              <span className="muted">
                {new Date(h.creato).toLocaleDateString("it-IT")}: {h.testo}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
