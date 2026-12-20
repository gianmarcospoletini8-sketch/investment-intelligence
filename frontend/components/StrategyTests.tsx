"use client";

// Prove di una strategia nelle ultime tarature con l'universo storico (ADR 0100).

import type { StrategyNumbers, StrategyTest } from "@/lib/api";
import { pct } from "@/lib/format";

export const TEST_LABELS: Record<StrategyTest["esito"], string> = {
  batte: "Promossa: batte l'S&P 500",
  pari_meno_rischio: "Pari con meno rischio",
  non_supera: "Non supera le prove",
  incompleta: "Prove incomplete",
  non_provata: "Non ancora provata",
  riferimento: "Riferimento",
};

export const OUTCOME_COLORS: Record<string, string> = {
  batte: "dato",
  pari_meno_rischio: "calcolo",
  misto: "ipotesi",
  non_supera: "ipotesi",
  non_replicabile: "interpretazione",
  riferimento: "interpretazione",
  guida: "interpretazione",
};

function halves(n: StrategyNumbers | null, ref = false): string {
  const m = ref ? n?.indice.meta : n?.meta;
  if (!m || m.length !== 2) return "n.d.";
  return `${pct(m[0])} / ${pct(m[1])}`;
}

function Row({ label, n }: { label: string; n: StrategyNumbers | null }) {
  if (!n) {
    return (
      <tr>
        <td>{label}</td>
        <td colSpan={4} className="muted">
          taratura non ancora fatta
        </td>
      </tr>
    );
  }
  const worse = n.rendimento_annuo !== null && n.indice.rendimento_annuo !== null && n.rendimento_annuo < n.indice.rendimento_annuo;
  return (
    <tr>
      <td>{label}</td>
      <td className={worse ? "warn-text" : ""}>
        {pct(n.rendimento_annuo)} <span className="muted">({pct(n.indice.rendimento_annuo)})</span>
      </td>
      <td>
        {halves(n)} <span className="muted">({halves(n, true)})</span>
      </td>
      <td>
        {pct(n.volatilita)} <span className="muted">({pct(n.indice.volatilita)})</span>
      </td>
      <td>
        {pct(n.perdita_massima)} <span className="muted">({pct(n.indice.perdita_massima)})</span>
      </td>
    </tr>
  );
}

export function StrategyTests({ tests, details = false }: { tests: StrategyTest[]; details?: boolean }) {
  if (!tests.length) return <p className="small muted">Non si puo&apos; provare con i dati della piattaforma.</p>;
  return (
    <>
      {tests.map((t) => (
        <div key={t.chiave} className="trial-text" style={{ marginBottom: 8 }}>
          <h4>
            {t.nome}{" "}
            <span className={`badge ${OUTCOME_COLORS[t.esito] ?? "interpretazione"}`}>{TEST_LABELS[t.esito]}</span>
          </h4>
          <table className="small">
            <thead>
              <tr>
                <th>Taratura</th>
                <th>Rendimento annuo (S&amp;P 500)</th>
                <th>Prima / seconda meta&apos;</th>
                <th>Volatilita&apos;</th>
                <th>Calo massimo</th>
              </tr>
            </thead>
            <tbody>
              <Row label="10 anni" n={t.dieci_anni} />
              <Row label="16 anni" n={t.sedici_anni} />
            </tbody>
          </table>
          {details && t.esito !== "riferimento" ? (
            <ul className="plain small">
              {[...t.controlli, ...t.controlli_rischio].map((c, i) => (
                <li key={i}>
                  {c.superata === null ? "○" : c.superata ? "✓" : "✗"} {c.prova}: <span className="muted">{c.dettaglio}</span>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ))}
    </>
  );
}

function cell(n: StrategyNumbers | null, k: "rendimento_annuo" | "volatilita") {
  if (!n) return <span className="muted">da fare</span>;
  return (
    <>
      {pct(n[k])} <span className="muted">({pct(n.indice[k])})</span>
    </>
  );
}

/** Una riga per strategia: per la pagina dell'elenco. */
export function StrategySummary({ tests }: { tests: StrategyTest[] }) {
  return (
    <table className="small">
      <thead>
        <tr>
          <th>Strategia</th>
          <th>Esito delle prove</th>
          <th>Rendimento annuo 10 anni (S&amp;P 500)</th>
          <th>Rendimento annuo 16 anni (S&amp;P 500)</th>
          <th>Volatilita&apos; 16 anni (S&amp;P 500)</th>
        </tr>
      </thead>
      <tbody>
        {tests.map((t) => (
          <tr key={t.chiave}>
            <td>{t.nome}</td>
            <td>
              <span className={`badge ${OUTCOME_COLORS[t.esito] ?? "interpretazione"}`}>{TEST_LABELS[t.esito]}</span>
            </td>
            <td>{cell(t.dieci_anni, "rendimento_annuo")}</td>
            <td>{cell(t.sedici_anni, "rendimento_annuo")}</td>
            <td>{cell(t.sedici_anni, "volatilita")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
