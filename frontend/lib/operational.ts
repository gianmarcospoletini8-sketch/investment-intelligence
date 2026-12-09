// Watchlist operativa (Fase 5.2, ADR 0026): piccole funzioni pure usate dalla pagina.

/** Legge un numero scritto all'italiana ("1.234,50", "12,5") o all'inglese ("12.5"). */
export function parseNumber(text: string): number | null {
  const s = text.trim().replace(/\s/g, "");
  if (!s) return null;
  let norm = s;
  if (s.includes(",")) norm = s.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(s)) norm = s.replace(/\./g, "");
  if (!/^-?\d+(\.\d+)?$/.test(norm)) return null;
  const n = Number(norm);
  return Number.isFinite(n) ? n : null;
}

export type CheckState = "ok" | "attenzione" | "no" | "da_fare";

/** Simbolo e testo di ogni stato: lo stato non e' mai affidato al solo colore. */
export const STATE_MARK: Record<CheckState, { icon: string; label: string; tone: string }> = {
  ok: { icon: "✓", label: "ok", tone: "var(--good)" },
  attenzione: { icon: "!", label: "attenzione", tone: "var(--warn)" },
  no: { icon: "✗", label: "no", tone: "var(--bad)" },
  da_fare: { icon: "○", label: "da fare", tone: "var(--text-secondary)" },
};

export const OUTCOME_MARK: Record<string, CheckState> = {
  pronto: "ok",
  con_riserve: "attenzione",
  non_pronto: "no",
};
