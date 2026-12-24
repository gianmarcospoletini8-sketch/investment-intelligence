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

/** Voce del menu: indirizzo, italiano, inglese. */
export type NavItem = readonly [string, string, string];

export interface NavGroup {
  key: string;
  it: string;
  en: string;
  items: ReadonlyArray<NavItem>;
}

/** Menu laterale: le pagine raccolte per scopo (ADR 0150). */
export const NAV_GROUPS: ReadonlyArray<NavGroup> = [
  {
    key: "giorno",
    it: "Ogni giorno",
    en: "Every day",
    items: [
      ["/inizia", "Inizia qui", "Start here"],
      ["/oggi", "Oggi", "Today"],
      ["/", "Titoli", "Stocks"],
      ["/notizie", "Notizie", "News"],
      ["/report", "Report", "Reports"],
    ],
  },
  {
    key: "decidere",
    it: "Decidere",
    en: "Decide",
    items: [
      ["/decisioni", "Decisioni", "Decisions"],
      ["/operativa", "Operativa", "Operations"],
      ["/confronto", "Confronto", "Compare"],
      ["/screener", "Screener", "Screener"],
      ["/diario", "Diario", "Journal"],
    ],
  },
  {
    key: "portafoglio",
    it: "Portafoglio e tasse",
    en: "Portfolio & taxes",
    items: [
      ["/portafogli", "Portafogli", "Portfolios"],
      ["/simulato", "Simulato", "Paper portfolio"],
      ["/obiettivi", "PAC e obiettivi", "Savings plans & goals"],
      ["/fiscale", "Fiscale", "Taxes"],
      ["/fine-anno", "Fine anno", "Year end"],
    ],
  },
  {
    key: "strategie",
    it: "Strategie",
    en: "Strategies",
    items: [
      ["/strategie", "Strategie d'investimento", "Investment strategies"],
      ["/arena", "Arena", "Arena"],
      ["/taratura", "Taratura", "Calibration"],
      ["/backtest", "Backtest", "Backtest"],
      ["/e-se-avessi", "E se avessi…", "What if…"],
    ],
  },
  {
    key: "mercati",
    it: "Mercati",
    en: "Markets",
    items: [
      ["/indici", "Indici", "Indices"],
      ["/ucits", "ETF europei", "European ETFs"],
      ["/btp", "Calcolatore BTP", "Bond calculator"],
      ["/regimi", "Regimi", "Regimes"],
      ["/scenario", "Scenari", "Scenarios"],
      ["/sensibilita", "Sensibilità", "Sensitivity"],
    ],
  },
  {
    key: "sistema",
    it: "Sistema",
    en: "System",
    items: [
      ["/consumo-ai", "Consumo AI", "AI usage"],
      ["/prova-modelli", "Prova AI", "AI trial"],
      ["/calcoli", "Storico calcoli", "Calculation log"],
      ["/quarantena", "Quarantena", "Quarantine"],
    ],
  },
];

/** Tutte le voci del menu, senza gruppi. */
export const NAV: ReadonlyArray<NavItem> = NAV_GROUPS.flatMap((g) => g.items);

/** Indirizzo del menu a cui appartiene la pagina aperta; null se nessuno. */
export function activeHref(path: string): string | null {
  if (path === "/" || path.startsWith("/titolo/")) return "/";
  const hit = NAV.find(([h]) => h !== "/" && (path === h || path.startsWith(`${h}/`)));
  return hit ? hit[0] : null;
}
