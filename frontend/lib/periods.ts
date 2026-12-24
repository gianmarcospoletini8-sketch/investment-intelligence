// Periodi dei grafici dei titoli (ADR 0136). Funzioni pure, verificate da periods.test.ts.
// Le date sono testi AAAA-MM-GG: si confrontano in ordine alfabetico, senza fusi orari.

/** Mesi di ogni periodo; 0 = 1 giorno, 1 settimana e "Max". */
export const PERIODS: ReadonlyArray<{ id: string; label: string; title: string; months: number }> = [
  { id: "1g", label: "1g", title: "1 giorno", months: 0 },
  { id: "1s", label: "1sett", title: "1 settimana", months: 0 },
  { id: "1m", label: "1m", title: "1 mese", months: 1 },
  { id: "6m", label: "6m", title: "6 mesi", months: 6 },
  ...Array.from({ length: 10 }, (_, i) => ({
    id: `${i + 1}a`,
    label: `${i + 1}a`,
    title: i === 0 ? "1 anno" : `${i + 1} anni`,
    months: 12 * (i + 1),
  })),
  { id: "max", label: "Max", title: "Tutta la storia disponibile", months: 0 },
];
export const MAX = "max";

/** Un periodo pronto, oppure le date scritte dall'utente (vuota = nessun limite). */
export type Selection = { preset: string } | { from: string; to: string };

/** Intervallo da disegnare, estremi compresi. */
export interface Window {
  from: string;
  to: string;
}

const iso = (d: Date) => d.toISOString().slice(0, 10);

export function daysBefore(day: string, days: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - days);
  return iso(d);
}

/** Stesso giorno, ``months`` mesi prima; se quel mese e' piu' corto, il suo ultimo giorno. */
export function monthsBefore(day: string, months: number): string {
  const [y, m, d] = day.split("-").map(Number);
  const last = new Date(Date.UTC(y, m - months, 0)).getUTCDate();
  return iso(new Date(Date.UTC(y, m - 1 - months, Math.min(d, last))));
}

/** Mentre si scrive l'anno il browser passa date come 0002-01-01: non sono ancora una scelta. */
export function typedDate(value: string): string {
  return value >= "1900-01-01" ? value : "";
}

/** Intervallo da disegnare; i periodi pronti si contano all'indietro dall'ultimo prezzo. */
export function windowFor(sel: Selection, lastDate: string): Window {
  if ("from" in sel) return { from: typedDate(sel.from) || "0000", to: typedDate(sel.to) || "9999" };
  if (sel.preset === MAX) return { from: "0000", to: "9999" };
  const p = PERIODS.find((x) => x.id === sel.preset);
  if (p?.months) return { from: monthsBefore(lastDate, p.months), to: lastDate };
  return { from: daysBefore(lastDate, sel.preset === "1g" ? 1 : 7), to: lastDate };
}

/** Le due date sono in ordine sbagliato. */
export function reversed(sel: Selection): boolean {
  if (!("from" in sel)) return false;
  const [a, b] = [typedDate(sel.from), typedDate(sel.to)];
  return a !== "" && b !== "" && a > b;
}

/** Posizioni [inizio, fine) delle date dentro l'intervallo; ``dates`` e' in ordine. */
export function indexRange(dates: string[], w: Window): [number, number] {
  const a = dates.findIndex((d) => d >= w.from);
  if (a < 0) return [0, 0];
  let b = dates.length;
  while (b > a && dates[b - 1] > w.to) b--;
  return [a, b];
}

const ROME = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Europe/Rome",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});

/** Orario UTC in ora italiana, "AAAA-MM-GG HH:MM". */
export function romeTime(utc: string): string {
  return ROME.format(new Date(utc));
}

/** "AAAA-MM-GG" in "GG/MM/AAAA". */
export function italianDate(day: string): string {
  return day.slice(0, 10).split("-").reverse().join("/");
}
