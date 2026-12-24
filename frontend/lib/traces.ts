// Taglio per periodo delle serie di un grafico Plotly (ADR 0136). Funzioni pure, verificate
// da traces.test.ts.
import { MAX, PERIODS, type Window, windowFor } from "./periods.ts";

export type Trace = { x?: unknown } & Record<string, unknown>;

/** Giorno AAAA-MM-GG di un valore dell'asse ("2026-12", "2026-12-23T22:00..."), o null. */
export function dayOf(x: unknown): string | null {
  if (typeof x !== "string" || !/^\d{4}-\d{2}/.test(x)) return null;
  return x.length === 7 ? `${x}-01` : x.slice(0, 10);
}

/** Tutti i giorni presenti nelle serie, in ordine e senza doppioni. */
export function traceDays(traces: Trace[]): string[] {
  const out = new Set<string>();
  for (const t of traces) for (const x of Array.isArray(t.x) ? t.x : []) out.add(dayOf(x) ?? "");
  out.delete("");
  return [...out].sort();
}

/** Tiene i punti dentro l'intervallo in tutti gli elenchi lunghi quanto x (y, testi, colori). */
export function cutTrace(t: Trace, w: Window): Trace {
  if (!Array.isArray(t.x) || !t.x.some((x) => dayOf(x))) return t;
  const n = t.x.length;
  const keep = t.x.map((x) => {
    const d = dayOf(x);
    return d !== null && d >= w.from && d <= w.to;
  });
  const cut = (v: unknown): unknown => {
    if (Array.isArray(v)) return v.length === n ? v.filter((_, i) => keep[i]) : v;
    if (v && typeof v === "object")
      return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, cut(x)]));
    return v;
  };
  return cut(t) as Trace;
}

/** Periodi che hanno senso per questi dati: piu' corti dello storico e con almeno 3 punti.
 * "Max" c'e' sempre. */
export function usefulPresets(days: string[]): string[] {
  if (!days.length) return [MAX];
  const last = days[days.length - 1];
  const fits = PERIODS.filter((p) => {
    if (!p.months) return false;
    const { from } = windowFor({ preset: p.id }, last);
    return from > days[0] && days.filter((d) => d >= from).length >= 3;
  });
  return [...fits.map((p) => p.id), MAX];
}
