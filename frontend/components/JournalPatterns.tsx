"use client";

import type { JournalPatterns } from "@/lib/api";

/** Errori ricorrenti dalle decisioni del diario (ADR 0054). */
export function JournalPatternsView({ p }: { p: JournalPatterns }) {
  if (!p.decisioni) return <p className="small muted">Servono decisioni nel diario per cercare abitudini ricorrenti.</p>;
  return (
    <>
      {p.trovate.length ? null : <p className="small">Nessuna abitudine ricorrente trovata nelle {p.decisioni} decisioni.</p>}
      {p.abitudini.map((a) => (
        <div key={a.key} className={a.found ? "notice" : "small"} style={{ marginBottom: 8 }}>
          <strong style={{ color: a.found ? "#c62828" : undefined }}>
            {a.found ? "✗ " : "✓ "}
            {a.label}
          </strong>
          <div className="small">{a.text}</div>
          {a.found ? (
            <div className="small">
              {a.examples.length ? `Decisioni n. ${a.examples.join(", ")}. ` : ""}
              {a.hint}
            </div>
          ) : null}
        </div>
      ))}
      <p className="small muted">{p.nota}</p>
    </>
  );
}
