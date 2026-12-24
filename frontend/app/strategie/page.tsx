"use client";

// Modalita' Strategie d'investimento (ADR 0100): le strategie che hanno battuto il mercato o
// reso quanto lui con meno rischio, spiegate scheda per scheda e messe alla prova nella Taratura.

import Link from "next/link";
import { useState } from "react";
import { ErrorNote, useLoad } from "@/components/bits";
import { OUTCOME_COLORS, StrategySummary, TEST_LABELS } from "@/components/StrategyTests";
import { api, type StrategyCard, type StrategyTest } from "@/lib/api";

const FAMILY_NAMES: Record<string, string> = {
  guida: "Da leggere prima",
  "nuove strategie": "Le nuove strategie della piattaforma",
  "indici e portafogli": "Indici e portafogli classici",
  fattori: "Fattori: scegliere i titoli",
  "tendenza e allocazione": "Tendenza e allocazione fra attivita'",
  "grandi investitori ed eventi": "Grandi investitori ed eventi societari",
  comportamento: "Comportamento e strategie non replicabili",
};

function Card({ s }: { s: StrategyCard }) {
  const best = s.prove.find((t) => t.esito === "batte") ?? s.prove.find((t) => t.esito === "pari_meno_rischio");
  return (
    <div className="trial-text">
      <h4>
        <Link href={`/strategie/${s.id}`}>{s.titolo}</Link>
      </h4>
      <p className="small">
        <span className={`badge ${OUTCOME_COLORS[s.esito] ?? "interpretazione"}`}>{s.esito_nome}</span>{" "}
        <span className="muted">
          {s.origine}
          {s.autori ? ` · ${s.autori}` : ""}
        </span>
      </p>
      <p className="small">{s.sommario}</p>
      {s.prove.length ? (
        <p className="small muted">
          Nella tua Taratura:{" "}
          {best
            ? `${best.nome} - ${TEST_LABELS[best.esito]}`
            : s.prove.every((t) => t.esito === "non_provata")
              ? "non ancora provata"
              : s.prove.map((t) => TEST_LABELS[t.esito]).join(", ")}
        </p>
      ) : null}
      <Link href={`/strategie/${s.id}`} className="small">
        Leggi la scheda completa
      </Link>
    </div>
  );
}

export default function Strategie() {
  const r = useLoad(() => api.strategyLibrary(), []);
  const [filter, setFilter] = useState<string>("");
  const d = r.data;
  const all: StrategyTest[] = d ? d.schede.find((s) => s.id === "nuove-strategie")?.prove ?? [] : [];
  return (
    <>
      <h1>Strategie d&apos;investimento</h1>
      <p>
        Le strategie che nella ricerca pubblicata o nei risultati reali hanno <strong>battuto il mercato</strong>, hanno reso{" "}
        <strong>quanto il mercato</strong> o <strong>quasi quanto il mercato con meno oscillazioni</strong>: ogni scheda spiega
        regole, origine, prove, punti deboli e come la piattaforma la mette alla prova sui tuoi dati. Dalle schede sono nate
        dieci strategie nuove, provate nella Taratura contro l&apos;S&amp;P 500 con le stesse regole severe di tutte le altre.
      </p>
      <ErrorNote error={r.error} />
      {r.loading ? <p className="muted">Caricamento...</p> : null}
      {d ? (
        <>
          <div className="card">
            <h2>Le nuove strategie alla prova</h2>
            <p className="small muted">
              Dalle ultime tarature con l&apos;universo storico:{" "}
              {d.tarature.dieci_anni ? `10 anni del ${d.tarature.dieci_anni.creata.slice(0, 10)}` : "manca quella a 10 anni"},{" "}
              {d.tarature.sedici_anni ? `16 anni del ${d.tarature.sedici_anni.creata.slice(0, 10)}` : "manca quella a 16 anni"}.
              Tra parentesi l&apos;S&amp;P 500 nello stesso periodo. Promossa = batte l&apos;indice in entrambe le meta&apos; dei due
              periodi e supera lo Sharpe sgonfiato; pari con meno rischio = al massimo {d.regole.pari_margine * 100} punto l&apos;anno
              sotto l&apos;indice in ogni meta&apos;, con volatilita&apos; non oltre il {d.regole.volatilita_massima * 100}% della sua.
            </p>
            {!d.tarature.dieci_anni && !d.tarature.sedici_anni ? (
              <p className="notice">
                Le nuove strategie partono alla prossima Taratura con &quot;Universo storico&quot; (10 e 16 anni): da quel momento qui
                compaiono i risultati.
              </p>
            ) : null}
            <StrategySummary tests={all} />
            <p className="small">
              <Link href="/strategie/nuove-strategie">Come sono costruite le nuove strategie e perche&apos;</Link>
            </p>
          </div>
          <p className="actions">
            <span className="seg">
              <button onClick={() => setFilter("")} aria-pressed={!filter}>
                Tutte
              </button>
              {Object.entries(d.esiti).map(([k, v]) => (
                <button key={k} onClick={() => setFilter(k)} aria-pressed={filter === k}>
                  {v}
                </button>
              ))}
            </span>
          </p>
          {d.famiglie.map((f) => {
            const cards = d.schede.filter((s) => s.famiglia === f && (!filter || s.esito === filter));
            if (!cards.length) return null;
            return (
              <section key={f} className="group">
                <h2>{FAMILY_NAMES[f] ?? f}</h2>
                <div className="grid3">
                  {cards.map((s) => (
                    <Card key={s.id} s={s} />
                  ))}
                </div>
              </section>
            );
          })}
          <p className="small muted">{d.avvertenza}</p>
        </>
      ) : null}
    </>
  );
}
