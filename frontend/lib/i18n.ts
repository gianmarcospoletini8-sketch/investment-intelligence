// Lingua dell'interfaccia (ADR 0120): italiano predefinito, inglese a scelta. Funzioni pure,
// usate dal fornitore React in components/LangProvider.tsx e verificate da i18n.test.ts.

export type Lang = "it" | "en";

export const LANG_KEY = "iip_lingua";

/** Legge la lingua salvata; qualunque altro valore = italiano. */
export function parseLang(saved: string | null | undefined): Lang {
  return saved === "en" ? "en" : "it";
}

/** Sceglie il testo nella lingua: un solo posto dove convivono le due versioni. */
export function pick(lang: Lang, it: string, en: string): string {
  return lang === "en" ? en : it;
}

/** Voci del menu in alto: indirizzo, italiano, inglese. */
export const NAV: ReadonlyArray<readonly [string, string, string]> = [
  ["/inizia", "Inizia qui", "Start here"],
  ["/oggi", "Oggi", "Today"],
  ["/arena", "Arena", "Arena"],
  ["/strategie", "Strategie d'investimento", "Investment strategies"],
  ["/", "Titoli", "Stocks"],
  ["/decisioni", "Decisioni", "Decisions"],
  ["/confronto", "Confronto", "Compare"],
  ["/operativa", "Operativa", "Operations"],
  ["/notizie", "Notizie", "News"],
  ["/report", "Report", "Reports"],
  ["/diario", "Diario", "Journal"],
  ["/simulato", "Simulato", "Paper portfolio"],
  ["/e-se-avessi", "E se avessi…", "What if…"],
  ["/btp", "Calcolatore BTP", "Bond calculator"],
  ["/indici", "Indici", "Indices"],
  ["/obiettivi", "PAC e obiettivi", "Savings plans & goals"],
  ["/regimi", "Regimi", "Regimes"],
  ["/sensibilita", "Sensibilità", "Sensitivity"],
  ["/scenario", "Scenari", "Scenarios"],
  ["/fiscale", "Fiscale", "Taxes"],
  ["/fine-anno", "Fine anno", "Year end"],
  ["/ucits", "ETF europei", "European ETFs"],
  ["/taratura", "Taratura", "Calibration"],
  ["/prova-modelli", "Prova AI", "AI trial"],
  ["/consumo-ai", "Consumo AI", "AI usage"],
  ["/screener", "Screener", "Screener"],
  ["/portafogli", "Portafogli", "Portfolios"],
  ["/backtest", "Backtest", "Backtest"],
  ["/calcoli", "Storico calcoli", "Calculation log"],
  ["/quarantena", "Quarantena", "Quarantine"],
];
