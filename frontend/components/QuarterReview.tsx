"use client";

import { useState } from "react";
import { ErrorNote, Tile, useLoad } from "@/components/bits";
import { api, type QuarterOutcome, type QuarterText } from "@/lib/api";
import { pct } from "@/lib/format";

function sp(x: number | null | undefined): string {
  return x == null ? "-" : `${x > 0 ? "+" : ""}${pct(x)}`;
}

function cases(title: string, list: QuarterOutcome[]) {
  if (list.length === 0) return null;
  return (
    <p className="small">
      {title}:{" "}
      {list.map((o, i) => (
        <span key={i}>
          {i > 0 ? "; " : ""}
          {o.titolo} ({o.azione.replace("_", " ")} il {o.giorno}){" "}
          {sp(o.eccesso)} sul benchmark
        </span>
      ))}
    </p>
  );
}

/** Bilancio di un trimestre: portafoglio simulato e decisioni del diario, con la rilettura di Claude (ADR 0085). */
export default function QuarterReviewView() {
  const [pick, setPick] = useState<{ anno?: number; trimestre?: number }>({});
  const d = useLoad(
    () => api.quarterReview(pick.anno, pick.trimestre),
    [pick.anno, pick.trimestre],
  );
  const [text, setText] = useState<QuarterText | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  if (d.error) return <ErrorNote error={d.error} />;
  if (!d.data) return null;
  const r = d.data;
  const move = (delta: number) => {
    const n = r.anno * 4 + (r.numero - 1) + delta;
    setPick({ anno: Math.floor(n / 4), trimestre: (n % 4) + 1 });
    setText(null);
    setErr(null);
  };
  const ask = () => {
    setBusy(true);
    setErr(null);
    api
      .quarterExplain(r.anno, r.numero)
      .then(setText)
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };
  return (
    <div>
      <p>
        <button className="secondary" onClick={() => move(-1)}>&larr;</button>{" "}
        <strong>{r.trimestre}</strong>
        {r.in_corso ? " (in corso)" : ""}{" "}
        <button className="secondary" onClick={() => move(1)}>&rarr;</button>{" "}
        <span className="muted small">
          dal {r.dal} al {r.al}
        </span>
      </p>
      {r.vuoto ? (
        <p className="muted">
          Nessun ordine e nessuna voce del diario in questo trimestre.
        </p>
      ) : (
        <>
          <div className="tiles">
            <Tile
              k="Portafoglio simulato"
              v={sp(r.portafoglio)}
              sub={`benchmark ${sp(r.benchmark)}`}
            />
            <Tile k="Differenza" v={sp(r.differenza)} />
            <Tile
              k="Ordini eseguiti"
              v={r.ordini_eseguiti}
              sub={`${r.acquisti} acquisti, ${r.vendite} vendite`}
            />
            <Tile
              k="Decisioni"
              v={r.decisioni}
              sub={`${r.revisioni} revisioni, ${r.attese_annullate} attese annullate`}
            />
            <Tile
              k="Nella direzione giusta"
              v={`${r.decisioni_nella_direzione_giusta} su ${r.decisioni_valutate}`}
              sub="compro sopra il benchmark, vendo sotto"
            />
          </div>
          <p className="small">
            Realizzato {r.realizzato_eur.toFixed(2)} €, costi{" "}
            {r.costi_eur.toFixed(2)} €.
          </p>
          {cases("Meglio", r.migliori)}
          {cases("Peggio", r.peggiori)}
          {r.abitudini.length > 0 && (
            <p className="small">
              Abitudini trovate nel diario: {r.abitudini.join(", ")}.
            </p>
          )}
          <ErrorNote error={err} />
          {text?.testo && (
            <div>
              <p>{text.testo.sintesi}</p>
              <p className="small">
                <strong>Ha funzionato:</strong> {text.testo.ha_funzionato}
              </p>
              <p className="small">
                <strong>Non ha funzionato:</strong>{" "}
                {text.testo.non_ha_funzionato}
              </p>
              <p className="small">
                <strong>Regola per il prossimo trimestre:</strong>{" "}
                {text.testo.regola}
              </p>
            </div>
          )}
          {text && !text.testo && <p className="muted small">{text.nota}</p>}
          {!text && (
            <button onClick={ask} disabled={busy}>
              {busy
                ? "Claude rilegge..."
                : "Rilettura di Claude (circa 2-3 centesimi)"}
            </button>
          )}
        </>
      )}
      <p className="muted small">{r.nota}</p>
    </div>
  );
}
