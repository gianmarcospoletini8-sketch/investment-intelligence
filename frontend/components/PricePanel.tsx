"use client";

// Grafici dei titoli con il periodo a scelta (ADR 0136): da 1 giorno a 10 anni, o due date.
import type { Data } from "plotly.js";
import { useEffect, useState } from "react";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import TechnicalView from "@/components/TechnicalView";
import { PriceChart } from "@/components/Views";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type ChartNote, type Intraday } from "@/lib/api";
import {
  PERIODS,
  type Selection,
  indexRange,
  italianDate,
  monthsBefore,
  reversed,
  romeTime,
  typedDate,
  windowFor,
} from "@/lib/periods";

const TEN_YEARS = 3700; // giorni, con qualche giorno di margine
const EVERYTHING = 36500;

const today = () => new Date().toISOString().slice(0, 10);

function PeriodPicker({
  sel,
  onChange,
  intraday,
  asOf,
}: {
  sel: Selection;
  onChange: (s: Selection) => void;
  /** Mostra anche 1 giorno e 1 settimana. */
  intraday: boolean;
  asOf?: string;
}) {
  const custom = "from" in sel ? sel : null;
  const max = asOf ?? today();
  const edit = (part: Partial<{ from: string; to: string }>) => {
    const next = { from: custom?.from ?? "", to: custom?.to ?? "", ...part };
    onChange(next.from || next.to ? next : { preset: "1a" });
  };
  return (
    <div className="actions" style={{ marginBottom: 10 }}>
      <span className="seg" style={{ flexWrap: "wrap" }} role="group" aria-label="Periodo del grafico">
        {PERIODS.filter((p) => intraday || p.months > 0).map((p) => {
          const on = "preset" in sel && sel.preset === p.id;
          const blocked = p.id === "1g" && !!asOf;
          return (
            <button
              key={p.id}
              className={on ? undefined : "secondary"}
              aria-pressed={on}
              disabled={blocked}
              title={blocked ? "Non disponibile nella vista storica: i prezzi dentro la giornata non si salvano" : p.title}
              onClick={() => onChange({ preset: p.id })}
            >
              {p.label}
            </button>
          );
        })}
      </span>
      <label className="small">
        dal <input type="date" value={custom?.from ?? ""} max={max} onChange={(e) => edit({ from: e.target.value })} />
      </label>
      <label className="small">
        al <input type="date" value={custom?.to ?? ""} max={max} onChange={(e) => edit({ to: e.target.value })} />
      </label>
      {custom ? (
        <button className="link" onClick={() => onChange({ preset: "1a" })}>
          Togli le date
        </button>
      ) : null}
    </div>
  );
}

const REVERSED = 'La data "dal" viene dopo la data "al": correggi una delle due.';

function IntradayChart({ d }: { d: Intraday }) {
  const times = d.times.map(romeTime);
  const week = d.range === "1s";
  // Settimana: punti equidistanti, cosi' notti e fine settimana non lasciano buchi.
  const starts = times.flatMap((t, i) => (i === 0 || t.slice(0, 10) !== times[i - 1].slice(0, 10) ? [i] : []));
  const last = times[times.length - 1];
  return (
    <>
      <Chart
        data={[
          {
            type: "scatter",
            mode: "lines",
            x: week ? times.map((_, i) => i) : times,
            y: d.close,
            text: times.map((t) => `${italianDate(t)} ${t.slice(11)}`),
            line: { color: SERIES_1, width: 2 },
            hovertemplate: `%{text}: %{y:,.2f} ${d.currency}<extra></extra>`,
            name: "Prezzo",
          } as Data,
        ]}
        layout={{
          height: 300,
          hovermode: "closest",
          hoverdistance: 100,
          xaxis: week
            ? { ...AXIS, tickvals: starts, ticktext: starts.map((i) => italianDate(times[i]).slice(0, 5)) }
            : { ...AXIS, type: "date", tickformat: "%H:%M" },
          yaxis: { ...AXIS, title: { text: d.currency } },
          showlegend: false,
        }}
      />
      <p className="small muted">
        {week ? "Ultime 5 sedute, un prezzo ogni 30 minuti" : `Seduta del ${italianDate(last)}, un prezzo ogni 5 minuti`}. Ora
        italiana; ultimo prezzo {week ? `${italianDate(last)} ` : ""}
        {last.slice(11)}. Fonte Yahoo (non ufficiale, può essere in ritardo di 15-20 minuti), scaricato alle{" "}
        {romeTime(d.retrieved_at).slice(11)} e non salvato: serve solo per il grafico, non entra nei calcoli.
      </p>
    </>
  );
}

export default function PricePanel({ id, asOf, notes }: { id: string; asOf?: string; notes: ChartNote[] }) {
  const [sel, setSel] = useState<Selection>({ preset: "1a" });
  const [days, setDays] = useState(TEN_YEARS);
  const prices = useLoad(() => api.prices(id, days, asOf), [id, days, asOf]);
  const [live, setLive] = useState<{ range: string; data?: Intraday; error?: string } | null>(null);

  const range = !asOf && "preset" in sel && (sel.preset === "1g" || sel.preset === "1s") ? sel.preset : null;
  useEffect(() => {
    if (!range) return;
    let current = true;
    api
      .intraday(id, range)
      .then((data) => current && setLive({ range, data }))
      .catch((e: Error) => current && setLive({ range, error: e.message }));
    return () => {
      current = false;
    };
  }, [id, range]);

  const pick = (s: Selection) => {
    setLive(null);
    setSel(s);
    // Date prima dei 10 anni gia' caricati: si chiede tutto lo storico salvato.
    if ("from" in s) {
      const from = typedDate(s.from);
      if ((from && from < monthsBefore(asOf ?? today(), 120)) || (!from && typedDate(s.to))) setDays(EVERYTHING);
    }
  };

  const picker = <PeriodPicker sel={sel} onChange={pick} intraday asOf={asOf} />;
  if (range && !live) return <>{picker}<p className="muted small">Scarico i prezzi...</p></>;
  if (range && live?.data) return <>{picker}<IntradayChart d={live.data} /></>;
  if (range === "1g") return <>{picker}<ErrorNote error={live?.error ?? null} /></>;

  const p = prices.data;
  if (!p || prices.loading)
    return (
      <>
        {picker}
        <ErrorNote error={prices.error} />
        {prices.error ? null : <p className="muted small">Caricamento...</p>}
      </>
    );
  const w = windowFor(sel, p.last_date ?? today());
  const [a, b] = indexRange(p.dates, w);
  const shown = { ...p, dates: p.dates.slice(a, b), close: p.close.slice(a, b) };
  shown.split_applied = p.split_applied.filter((s) => b > a && s.data > p.dates[a]);
  // Qualche giorno di tolleranza: il primo giorno del periodo puo' essere festivo.
  const short = p.dates.length > 0 && w.from !== "0000" && p.dates[0] > w.from && a === 0 && gapDays(w.from, p.dates[0]) > 10;
  return (
    <>
      {picker}
      <ErrorNote error={prices.error} />
      {range === "1s" ? (
        <p className="small muted">Mostro le chiusure di ogni giorno: {live?.error}.</p>
      ) : null}
      {reversed(sel) ? (
        <div className="notice">{REVERSED}</div>
      ) : p.dates.length && a === b ? (
        <div className="notice">
          Nessun prezzo salvato in queste date: lo storico va dal {italianDate(p.dates[0])} al{" "}
          {italianDate(p.dates[p.dates.length - 1])}.
        </div>
      ) : (
        <PriceChart p={shown} notes={notes} />
      )}
      {short && a !== b ? (
        <p className="small muted">
          I prezzi salvati partono dal {italianDate(p.dates[0])}: il periodo scelto è più lungo, il grafico mostra tutto
          quello che c&apos;è.
        </p>
      ) : null}
    </>
  );
}

function gapDays(a: string, b: string): number {
  return (Date.parse(b) - Date.parse(a)) / 86_400_000;
}

/** Analisi tecnica con lo stesso selettore; niente 1 giorno e 1 settimana: gli indicatori
 * sono calcolati sulle chiusure giornaliere. */
export function TechnicalPanel({ id, asOf }: { id: string; asOf?: string }) {
  const [sel, setSel] = useState<Selection>({ preset: "1a" });
  const base = asOf ?? today();
  const from = windowFor(sel, base).from;
  // Un anno in piu' di quello mostrato: la media a 200 sedute deve gia' esserci all'inizio.
  const years = from >= monthsBefore(base, 24) ? 3 : from >= monthsBefore(base, 121) ? 11 : 20;
  const tech = useLoad(() => api.technical(id, asOf, years), [id, asOf, years]);
  const last = tech.data?.dates.at(-1);
  return (
    <>
      <PeriodPicker sel={sel} onChange={setSel} intraday={false} asOf={asOf} />
      <ErrorNote error={tech.error} />
      {reversed(sel) ? (
        <div className="notice">{REVERSED}</div>
      ) : tech.data && !tech.loading ? (
        <TechnicalView t={tech.data} window={windowFor(sel, last ?? base)} />
      ) : !tech.error ? (
        <p className="muted small">Caricamento...</p>
      ) : null}
    </>
  );
}
