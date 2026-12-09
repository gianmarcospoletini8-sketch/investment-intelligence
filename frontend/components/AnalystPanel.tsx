"use client";

import { useState } from "react";
import { CategoryBadge, ErrorNote, NatureBadge, useLoad } from "@/components/bits";
import { api, type Affermazione, type Analysis, type Evidence } from "@/lib/api";
import { dateTime, num } from "@/lib/format";

const SECTIONS: [keyof Omit<NonNullable<Analysis["output"]>, "confidenza" | "motivazione_confidenza">, string][] = [
  ["sintesi", "In sintesi"],
  ["punti_di_forza", "Punti di forza"],
  ["punti_deboli", "Punti deboli"],
  ["scenari", "Gli scenari"],
  ["rischi", "Rischi"],
  ["da_monitorare", "Da tenere d'occhio"],
  ["limiti_dei_dati", "Limiti dei dati"],
];

const STATUS: Record<Analysis["status"], { cls: string; text: string }> = {
  validated: { cls: "ok", text: "Validata: ogni numero corrisponde a un dato o calcolo salvato." },
  partial: {
    cls: "",
    text: "Validata in parte: le frasi con numeri non verificabili sono state tolte dal validatore.",
  },
  rejected: { cls: "error", text: "Respinta dal validatore." },
  refused: { cls: "error", text: "Claude ha rifiutato la richiesta: nessuna analisi prodotta." },
  error: { cls: "error", text: "Errore durante la richiesta a Claude." },
};

function EvidenceChip({ id, ev }: { id: string; ev?: Evidence }) {
  const [open, setOpen] = useState(false);
  return (
    <span className="tooltip-wrap">
      <span
        className="chip"
        tabIndex={0}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
      >
        {ev ? ev.text : id}
      </span>
      {open && ev ? (
        <span className="tooltip" role="tooltip">
          <strong>{ev.label}</strong>: {ev.text} <NatureBadge nature={ev.nature} />
          <br />
          <span className="muted">Fonte: {ev.source}</span>
          <br />
          <span className="muted">
            Evidenza {ev.id}, calcolo n. {ev.calc_run_id}
          </span>
        </span>
      ) : null}
    </span>
  );
}

export function Statement({ a, ev }: { a: Affermazione; ev: Map<string, Evidence> }) {
  return (
    <li className="statement">
      <CategoryBadge category={a.natura} /> {a.testo}
      {a.evidenze.map((id) => (
        <EvidenceChip key={id} id={id} ev={ev.get(id)} />
      ))}
    </li>
  );
}

export function AnalysisView({ a }: { a: Analysis }) {
  const ev = new Map((a.evidence?.evidence ?? []).map((e) => [e.id, e]));
  const st = STATUS[a.status];
  const out = a.output;
  return (
    <div>
      <div className={`notice ${st.cls}`}>
        {st.text}
        {a.validation?.error ? ` ${a.validation.error}` : ""}
        <div className="small muted">
          {dateTime(a.created_at)} · {a.model} · {a.validation?.attempts ?? 1} tentativ
          {(a.validation?.attempts ?? 1) > 1 ? "i" : "o"} · costo stimato {num(a.cost_usd, 3)} $ ·{" "}
          {a.validation?.final ? `${a.validation.final.numbers_checked} numeri verificati` : ""}
        </div>
      </div>
      {out ? (
        <>
          <p>
            Confidenza: <span className="conf">{out.confidenza}</span>{" "}
            <span className="small muted">(massimo consentito dalla piattaforma: {a.validation?.confidence_ceiling})</span>
          </p>
          <ul className="plain">
            <Statement a={out.motivazione_confidenza} ev={ev} />
          </ul>
          {SECTIONS.map(([key, title]) =>
            out[key].length ? (
              <div key={key}>
                <h3>{title}</h3>
                <ul className="plain">
                  {out[key].map((s, i) => (
                    <Statement key={i} a={s} ev={ev} />
                  ))}
                </ul>
              </div>
            ) : null,
          )}
          {a.validation?.final?.violations.length ? (
            <details className="small">
              <summary>Cosa ha tolto il validatore</summary>
              <ul>
                {a.validation.final.violations.map((v, i) => (
                  <li key={i}>
                    {v.where}: {v.rule} ({v.detail})
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
          <p className="small muted">
            Etichette: <CategoryBadge category="dato" /> dato ufficiale o osservato, <CategoryBadge category="calcolo" />{" "}
            calcolo della piattaforma, <CategoryBadge category="ipotesi" /> dipende da ipotesi,{" "}
            <CategoryBadge category="interpretazione" /> giudizio dell&apos;analista. Passa il mouse sui numeri grigi per la
            fonte.
          </p>
        </>
      ) : null}
    </div>
  );
}

export default function AnalystPanel({
  calcRunId,
  comparablesRunId,
}: {
  calcRunId: number;
  comparablesRunId?: number | null;
}) {
  const status = useLoad(() => api.aiStatus(), []);
  const list = useLoad(() => api.analyses(calcRunId), [calcRunId]);
  const [current, setCurrent] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function ask() {
    setBusy(true);
    setError(null);
    try {
      const a = await api.analyze(calcRunId, comparablesRunId);
      setCurrent(a);
      status.reload();
      list.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function open(id: number) {
    try {
      setCurrent(await api.analysis(id));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const s = status.data;
  return (
    <div>
      {s && !s.configured ? (
        <div className="notice">
          L&apos;analista AI non e&apos; ancora acceso: serve la chiave dell&apos;API di Claude nel file .env (guida in
          docs/ANALISTA-AI.md).
        </div>
      ) : null}
      <div className="actions">
        <button onClick={ask} disabled={busy || !s?.configured}>
          {busy ? "L'analista sta scrivendo (fino a un paio di minuti)..." : "Chiedi all'analista AI"}
        </button>
        {s ? (
          <span className="small muted">
            Spesa del mese {num(s.spent_this_month_usd, 2)} $ su un limite di {num(s.monthly_budget_usd, 2)} $ ·{" "}
            {s.model}
            {comparablesRunId ? " · include i multipli" : ""}
          </span>
        ) : null}
      </div>
      <ErrorNote error={error} />
      {list.data && list.data.length ? (
        <p className="small">
          Analisi precedenti di questo calcolo:{" "}
          {list.data.map((a) => (
            <a key={a.id} href="#" onClick={(e) => (e.preventDefault(), open(a.id))} style={{ marginRight: 10 }}>
              n. {a.id} ({a.status}, {dateTime(a.created_at)})
            </a>
          ))}
        </p>
      ) : null}
      {current ? <AnalysisView a={current} /> : null}
    </div>
  );
}
