"use client";

// Una scheda della modalita' Strategie d'investimento (ADR 0100).

import Link from "next/link";
import { useParams } from "next/navigation";
import { ErrorNote, useLoad } from "@/components/bits";
import { OUTCOME_COLORS, StrategyTests } from "@/components/StrategyTests";
import { api } from "@/lib/api";
import { parseBlocks, spans } from "@/lib/markdown";

function Text({ text }: { text: string }) {
  return (
    <>
      {spans(text).map((s, i) => (s.bold ? <strong key={i}>{s.text}</strong> : <span key={i}>{s.text}</span>))}
    </>
  );
}

export default function Scheda() {
  const id = decodeURIComponent(useParams<{ id: string }>().id);
  const r = useLoad(() => api.strategy(id), [id]);
  const d = r.data;
  return (
    <>
      <p className="small">
        <Link href="/strategie">Tutte le strategie</Link>
      </p>
      <ErrorNote error={r.error} />
      {r.loading ? <p className="muted">Caricamento...</p> : null}
      {d ? (
        <>
          <h1>{d.titolo}</h1>
          <p className="small">
            <span className={`badge ${OUTCOME_COLORS[d.esito] ?? "interpretazione"}`}>{d.esito_nome}</span>{" "}
            <span className="muted">
              {d.famiglia} · {d.origine}
              {d.autori ? ` · ${d.autori}` : ""}
            </span>
          </p>
          <div className="card">
            {parseBlocks(d.testo).map((b, i) => {
              if (b.kind === "h2") return <h2 key={i}>{b.text}</h2>;
              if (b.kind === "h3") return <h3 key={i}>{b.text}</h3>;
              if (b.kind === "p")
                return (
                  <p key={i}>
                    <Text text={b.text} />
                  </p>
                );
              const items = b.items.map((x, j) => (
                <li key={j}>
                  <Text text={x} />
                </li>
              ));
              return b.kind === "ul" ? <ul key={i}>{items}</ul> : <ol key={i}>{items}</ol>;
            })}
          </div>
          <div className="card">
            <h2>Alla prova sui tuoi dati</h2>
            <p className="small muted">
              Ultime tarature con l&apos;universo storico (titoli che a ogni data erano davvero nell&apos;S&amp;P 500, imposte italiane e
              commissioni). Tra parentesi l&apos;S&amp;P 500 nello stesso periodo.
            </p>
            <StrategyTests tests={d.prove} details />
          </div>
          <p className="small muted">{d.avvertenza}</p>
        </>
      ) : null}
    </>
  );
}
