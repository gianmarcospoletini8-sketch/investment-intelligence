"use client";

// Modalita' didattica (ADR 0132): un pannello con la spiegazione dei termini che compaiono
// nella pagina aperta. Si accende e spegne dall'intestazione; la scelta resta nel browser.

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { findTerms, type Term } from "@/lib/glossary";

const KEY = "iip_didattica";

export default function Didactic() {
  const [on, setOn] = useState(false);
  const [terms, setTerms] = useState<Term[]>([]);
  const path = usePathname();

  useEffect(() => {
    setOn(window.localStorage.getItem(KEY) === "1");
  }, []);

  useEffect(() => {
    if (!on) return;
    const scan = () => {
      const main = document.querySelector("main");
      setTerms(main ? findTerms(main.innerText) : []);
    };
    scan();
    const t = window.setTimeout(scan, 2500); // dopo il caricamento dei dati
    return () => window.clearTimeout(t);
  }, [on, path]);

  const toggle = () => {
    const next = !on;
    setOn(next);
    window.localStorage.setItem(KEY, next ? "1" : "0");
  };

  return (
    <>
      <button
        className="link small no-print"
        title="Spiegazione dei termini di questa pagina"
        aria-pressed={on}
        onClick={toggle}
      >
        {on ? "Didattica ✓" : "Didattica"}
      </button>
      {on ? (
        <aside
          className="didactic no-print"
          aria-label="Glossario della pagina"
        >
          <div className="actions" style={{ justifyContent: "space-between" }}>
            <strong>Termini in questa pagina</strong>
            <button
              className="link small"
              onClick={() => {
                const main = document.querySelector("main");
                setTerms(main ? findTerms(main.innerText) : []);
              }}
            >
              Aggiorna
            </button>
          </div>
          {terms.length ? (
            <dl>
              {terms.map((t) => (
                <div key={t.id}>
                  <dt>{t.label}</dt>
                  <dd>{t.text}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="small muted">
              Nessun termine del glossario in questa pagina (o dati ancora in
              caricamento: premi Aggiorna).
            </p>
          )}
        </aside>
      ) : null}
    </>
  );
}
