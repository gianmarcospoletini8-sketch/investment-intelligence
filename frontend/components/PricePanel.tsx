"use client";

// Grafici dei titoli con il periodo a scelta (ADR 0136): da 1 giorno a 10 anni, o due date.
import type { Data } from "plotly.js";
import { useEffect, useState } from "react";
import Chart, { AXIS, SERIES_1 } from "@/components/Plot";
import TechnicalView from "@/components/TechnicalView";
import PeriodPicker, { Reversed, today } from "@/components/PeriodPicker";
import { PriceChart } from "@/components/Views";
import { ErrorNote, useLoad } from "@/components/bits";
import { api, type ChartNote, type Intraday, type Prices } from "@/lib/api";
import {
  MAX,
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
/** Senza 1 giorno e 1 settimana. */
const DAILY = PERIODS.filter((p) => p.months > 0 || p.id === MAX);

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
  const [live, setLive] = useState<{ range: Intraday["range"]; data?: Intraday; error?: string } | null>(null);

  const stored = prices.data;
  const preset = "preset" in sel ? sel.preset : null;
  const from = "from" in sel ? typedDate(sel.from) : "";
  // Tutta la storia: "Max", oppure una data prima dei prezzi salvati.
  const beyond = !!stored && !prices.loading && !!from && (!stored.dates.length || from < stored.dates[0]);
  const range = asOf ? null : preset === "1g" || preset === "1s" ? preset : preset === MAX || beyond ? "max" : null;
  useEffect(() => {
    if (!range) return;
    let current = true;
    setLive(null);
    api
      .intraday(id, range)
      .then((data) => current && setLive({ range, data }))
      .catch((e: Error) => current && setLive({ range, error: e.message }));
    return () => {
      current = false;
    };
  }, [id, range]);

  const pick = (s: Selection) => {
    setSel(s);
    // Oltre i 10 anni gia' caricati si chiede tutto lo storico salvato.
    const start = "from" in s ? typedDate(s.from) : "";
    if ("from" in s ? (start ? start < monthsBefore(asOf ?? today(), 120) : !!typedDate(s.to)) : s.preset === MAX)
      setDays(EVERYTHING);
  };

  const picker = <PeriodPicker sel={sel} onChange={pick} asOf={asOf} />;
  const now = range && live?.range === range ? live : null;
  if (range && !now) return <>{picker}<p className="muted small">Scarico i prezzi...</p></>;
  if (range && range !== "max" && now?.data) return <>{picker}<IntradayChart d={now.data} /></>;
  if (range === "1g") return <>{picker}<ErrorNote error={now?.error ?? null} /></>;

  const full = range === "max" && now?.data ? asPrices(now.data) : null;
  const p = full ?? stored;
  if (!p || (!full && prices.loading))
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
      <ErrorNote error={full ? null : prices.error} />
      {now?.error ? (
        <p className="small muted">
          Mostro {range === "max" ? "i prezzi salvati" : "le chiusure di ogni giorno"}: {now.error}.
        </p>
      ) : null}
      {reversed(sel) ? (
        <Reversed />
      ) : p.dates.length && a === b ? (
        <div className="notice">
          Nessun prezzo salvato in queste date: lo storico va dal {italianDate(p.dates[0])} al{" "}
          {italianDate(p.dates[p.dates.length - 1])}.
        </div>
      ) : (
        <PriceChart p={shown} notes={notes} />
      )}
      {full ? (
        <p className="small muted">
          Storia completa dal {italianDate(p.dates[0])}, scaricata ora da Yahoo (fonte non ufficiale) e non salvata: serve
          solo per il grafico, non entra nei calcoli.
        </p>
      ) : null}
      {short && a !== b ? (
        <p className="small muted">
          I prezzi salvati partono dal {italianDate(p.dates[0])}: il periodo scelto è più lungo, il grafico mostra tutto
          quello che c&apos;è.
        </p>
      ) : null}
    </>
  );
}

/** La storia completa di Yahoo nella forma dei prezzi salvati, per lo stesso grafico. */
function asPrices(d: Intraday): Prices {
  const dates = d.times.map((t) => t.slice(0, 10));
  return {
    instrument: d.instrument,
    source: d.source,
    currency: d.currency,
    adjustment: "split",
    available_sources: [d.source],
    split_applied: [],
    warnings: [],
    dates,
    close: d.close,
    last_date: dates.at(-1) ?? null,
  };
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
  const years = from >= monthsBefore(base, 24) ? 3 : from >= monthsBefore(base, 121) ? 11 : 60;
  const tech = useLoad(() => api.technical(id, asOf, years), [id, asOf, years]);
  const last = tech.data?.dates.at(-1);
  return (
    <>
      <PeriodPicker sel={sel} onChange={setSel} asOf={asOf} options={DAILY} />
      <ErrorNote error={tech.error} />
      {reversed(sel) ? (
        <Reversed />
      ) : tech.data && !tech.loading ? (
        <TechnicalView t={tech.data} window={windowFor(sel, last ?? base)} />
      ) : !tech.error ? (
        <p className="muted small">Caricamento...</p>
      ) : null}
    </>
  );
}
