// Formattazione all'italiana, coerente con il pacchetto di evidenze del backend.

export function num(x: number | null | undefined, decimals = 2): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return "n.d.";
  return x.toLocaleString("it-IT", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
    // "always": anche 1.234 (in italiano il separatore delle migliaia parte da 10.000)
    useGrouping: "always" as unknown as boolean,
  });
}

export function pct(x: number | null | undefined, decimals = 1): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return "n.d.";
  return `${num(x * 100, decimals)}%`;
}

/** Spazio che non va a capo: la valuta resta accanto al suo numero anche nelle tabelle strette. */
const NBSP = "\u00a0";

export function money(x: number | null | undefined, currency?: string | null): string {
  const s = num(x, 2);
  return s === "n.d." || !currency ? s : `${s}${NBSP}${currency}`;
}

export function amount(x: number | null | undefined, currency?: string | null): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return "n.d.";
  const a = Math.abs(x);
  const ccy = currency ? `${NBSP}${currency}` : "";
  if (a >= 1e9) return `${num(x / 1e9, 2)}${NBSP}mld${ccy}`;
  if (a >= 1e6) return `${num(x / 1e6, 2)}${NBSP}mln${ccy}`;
  return `${num(x, 0)}${ccy}`;
}

export function multiple(x: number | null | undefined): string {
  const s = num(x, 1);
  return s === "n.d." ? s : `${s}x`;
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return "n.d.";
  const d = new Date(iso);
  return d.toLocaleString("it-IT", { dateStyle: "medium", timeStyle: "short" });
}

// Natura del dato -> etichetta e spiegazione mostrate accanto a ogni valore.
export const NATURE: Record<string, { label: string; tone: string; help: string }> = {
  official: { label: "ufficiale", tone: "dato", help: "Pubblicato da un'autorita' (SEC, BCE, Fed)" },
  observed: { label: "osservato", tone: "dato", help: "Dato di mercato da un fornitore" },
  derived: { label: "calcolato", tone: "calcolo", help: "Calcolato dalla piattaforma da altri dati" },
  assumption: { label: "ipotesi", tone: "ipotesi", help: "Ipotesi esplicita, modificabile" },
  estimate: { label: "stima", tone: "ipotesi", help: "Stima su dati incompleti" },
  forecast: { label: "previsione", tone: "ipotesi", help: "Previsione" },
};
