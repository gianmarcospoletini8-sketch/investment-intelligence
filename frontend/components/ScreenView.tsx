"use client";

import Link from "next/link";
import { Warnings } from "@/components/bits";
import type { Screen, ScreenRow } from "@/lib/api";
import { num, pct } from "@/lib/format";

const SCORE_LABEL: Record<string, string> = {
  qualita: "Qualita'",
  convenienza: "Convenienza del prezzo",
  momentum: "Momentum",
  bassa_volatilita: "Bassa volatilita'",
  crescita: "Crescita",
};

function z(x: number | null | undefined) {
  if (x === null || x === undefined) return <span className="muted">n.d.</span>;
  return (x >= 0 ? "+" : "") + num(x, 2);
}

function Confidence({ r }: { r: ScreenRow }) {
  return (
    <span title={r.confidence_reasons.join("; ") || "nessuna riduzione"}>
      {num(r.confidence, 2)}
      {r.confidence_reasons.length ? <span className="muted"> ({r.confidence_reasons.length})</span> : null}
    </span>
  );
}

function Title({ id }: { id: string }) {
  return <Link href={`/titolo/${encodeURIComponent(id)}`}>{id}</Link>;
}

export default function ScreenView({ s }: { s: Screen }) {
  const scores = Object.keys(SCORE_LABEL);
  return (
    <>
      <p className="small muted">
        Dati noti al {s.as_of.slice(0, 10)} · filtri: {s.filters.length ? s.filters.join("; ") : "nessuno"} · ordine:{" "}
        {Object.entries(s.weights)
          .map(([k, w]) => `${SCORE_LABEL[k] ?? k} ${pct(w, 0)}`)
          .join(", ")}
      </p>
      <h2>
        Passano ({s.passed.length}
        {s.truncated ? ` + ${s.truncated} oltre il limite` : ""})
      </h2>
      {s.passed.length ? (
        <table className="small">
          <thead>
            <tr>
              <th>#</th>
              <th>Titolo</th>
              <th>Settore</th>
              {scores.map((k) => (
                <th key={k}>{SCORE_LABEL[k]}</th>
              ))}
              <th>Composito</th>
              <th title="0-1: il minimo tra la qualita' dei dati usati">Confidenza</th>
            </tr>
          </thead>
          <tbody>
            {s.passed.map((r) => (
              <tr key={r.id}>
                <td>{r.rank}</td>
                <td>
                  <Title id={r.id} />
                </td>
                <td>{r.sector ?? <span className="muted">-</span>}</td>
                {scores.map((k) => (
                  <td key={k}>{z(r.scores[k])}</td>
                ))}
                <td>
                  <strong>{z(r.composite)}</strong>
                </td>
                <td>
                  <Confidence r={r} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="muted">Nessun titolo soddisfa tutti i filtri con dati sufficienti.</p>
      )}
      <p className="small muted">
        Punteggi in deviazioni standard dalla media dei confrontabili ({s.passed[0]?.compared_with || "settore o universo"}).
        Qualita' dell&apos;azienda e convenienza del prezzo sono colonne separate: un&apos;azienda eccellente ma cara non
        sale solo per la qualita'. &quot;n.d.&quot; = dato mancante, oppure meno di 2 titoli con quel dato (un punteggio
        relativo richiede almeno un confronto); il composito manca se manca oltre meta' del peso.
      </p>

      <h2>Non valutabili ({s.not_evaluable.length})</h2>
      <p className="small muted">Nessun filtro fallisce, ma manca un dato: elencati per non premiare chi pubblica meno.</p>
      <table className="small">
        <tbody>
          {s.not_evaluable.map((r) => (
            <tr key={r.id}>
              <td>
                <Title id={r.id} />
              </td>
              <td>{r.missing.join("; ")}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>Non passano ({s.failed.length})</h2>
      <table className="small">
        <tbody>
          {s.failed.map((r) => (
            <tr key={r.id}>
              <td>
                <Title id={r.id} />
              </td>
              <td>{r.failed.join("; ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <Warnings items={s.avvisi} />
      <p className="small muted">{s.avvertenza}</p>
    </>
  );
}
