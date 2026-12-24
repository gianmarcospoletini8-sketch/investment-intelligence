"use client";

// Grafico con il tempo sull'asse e il periodo a scelta (ADR 0136): stessi parametri di Chart.
import type { Data } from "plotly.js";
import { useMemo, useState } from "react";
import PeriodPicker, { Reversed } from "@/components/PeriodPicker";
import Chart, { type ChartProps } from "@/components/Plot";
import { useTr } from "@/components/LangProvider";
import { MAX, PERIODS, type Selection, italianDate, reversed, windowFor } from "@/lib/periods";
import { type Trace, cutTrace, traceDays, usefulPresets } from "@/lib/traces";

export default function TimeChart({ initial = MAX, ...props }: ChartProps & { initial?: string }) {
  const tr = useTr();
  const [sel, setSel] = useState<Selection>({ preset: initial });
  const days = useMemo(() => traceDays(props.data as Trace[]), [props.data]);
  const presets = usefulPresets(days);
  // Serie troppo corta perche' un periodo tolga qualcosa: solo il grafico.
  if (presets.length <= 1) return <Chart {...props} />;
  // Con dati nuovi e piu' corti il periodo scelto puo' non esserci piu': si mostra tutto.
  const now: Selection = "preset" in sel && !presets.includes(sel.preset) ? { preset: MAX } : sel;
  const [first, last] = [days[0], days[days.length - 1]];
  const w = windowFor(now, last);
  const empty = !days.some((d) => d >= w.from && d <= w.to);
  const data = (props.data as Trace[]).map((t) => cutTrace(t, w)) as Data[];
  return (
    <>
      <div style={{ marginTop: 12 }}>
        <PeriodPicker
          sel={now}
          onChange={setSel}
          options={PERIODS.filter((p) => presets.includes(p.id))}
          initial={presets.includes(initial) ? initial : MAX}
        />
      </div>
      {reversed(now) ? (
        <Reversed />
      ) : empty ? (
        <div className="notice">
          {tr("Nessun dato in queste date: lo storico va dal", "No data for these dates: history runs from")}{" "}
          {italianDate(first)} {tr("al", "to")} {italianDate(last)}.
        </div>
      ) : (
        <Chart {...props} data={data} />
      )}
    </>
  );
}
