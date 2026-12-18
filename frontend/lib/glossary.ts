// Glossario della modalita' didattica (ADR 0132): spiegazioni brevi dei termini che la
// piattaforma usa, e ricerca dei termini presenti nel testo di una pagina.

export interface Term {
  id: string;
  label: string;
  // forme con cui il termine compare nelle pagine (confronto senza maiuscole)
  match: string[];
  text: string;
}

export const GLOSSARY: Term[] = [
  { id: "roic", label: "ROIC", match: ["roic"], text: "Rendimento del capitale investito: quanto utile operativo (dopo le imposte) l'azienda produce per ogni euro investito nell'attività. Sopra il costo del capitale (WACC) crea valore." },
  { id: "wacc", label: "WACC", match: ["wacc", "costo del capitale"], text: "Costo medio del capitale: il rendimento che azionisti e creditori chiedono insieme. Serve a scontare i flussi futuri nel DCF." },
  { id: "dcf", label: "DCF", match: ["dcf", "flussi di cassa scontati"], text: "Valutazione con i flussi di cassa futuri riportati a oggi. Il risultato dipende molto dalle ipotesi: per questo la piattaforma mostra Bear, Base e Bull." },
  { id: "bbb", label: "Bear / Base / Bull", match: ["bear", "bull"], text: "Tre scenari: pessimista (Bear), centrale (Base) e ottimista (Bull). Il valore vero non è noto: la distanza tra i tre dice quanta incertezza c'è." },
  { id: "mos", label: "Margine di sicurezza", match: ["margine di sicurezza", "prezzo di ingresso"], text: "Sconto richiesto sul valore Base prima di comprare, per proteggersi dagli errori di stima. Prezzo di ingresso = valore Base × (1 − margine)." },
  { id: "pe", label: "P/E", match: ["p/e", "pe "], text: "Prezzo diviso utile per azione: quanti anni di utili attuali paghi. Basso non vuol dire per forza conveniente (può essere un'azienda in difficoltà)." },
  { id: "fcf", label: "Flusso di cassa libero", match: ["flusso di cassa libero", "fcf", "flusso libero"], text: "Cassa generata dall'attività meno gli investimenti: quella che resta per dividendi, riacquisti o ridurre il debito." },
  { id: "ebitda", label: "EBITDA", match: ["ebitda"], text: "Utile prima di interessi, imposte e ammortamenti. Debito netto / EBITDA dice in quanti anni l'azienda ripagherebbe il debito." },
  { id: "eps", label: "Utile per azione", match: ["eps", "utile per azione"], text: "Utile netto diviso il numero di azioni. 'Diluito' conta anche le azioni che potrebbero nascere da opzioni e convertibili." },
  { id: "margin", label: "Margine operativo", match: ["margine operativo", "margine netto"], text: "Utile (operativo o netto) diviso i ricavi: quanto resta di ogni euro venduto." },
  { id: "sbc", label: "Stock option ai dipendenti", match: ["stock option", "sbc"], text: "Compensi pagati in azioni: non escono come cassa ma diluiscono gli azionisti. La piattaforma li sottrae dal flusso libero dove serve." },
  { id: "beta", label: "Beta", match: ["beta"], text: "Quanto il titolo si muove rispetto al mercato: 1 = come il mercato, 1,5 = il 50% in più nelle salite e nelle discese." },
  { id: "vol", label: "Volatilità", match: ["volatilità", "volatilita"], text: "Quanto oscillano i rendimenti, in percentuale annua. Non è il rischio di perdere tutto, ma misura quanto sarà movimentato il percorso." },
  { id: "dd", label: "Perdita massima (drawdown)", match: ["drawdown", "perdita massima"], text: "La discesa più ampia da un massimo al minimo successivo. Dice quanto sarebbe stato difficile restare investiti." },
  { id: "sharpe", label: "Sharpe", match: ["sharpe"], text: "Rendimento in più rispetto alla liquidità diviso la volatilità: quanto rendimento per unità di rischio." },
  { id: "var", label: "VaR / CVaR", match: ["var ", "cvar", "valore a rischio"], text: "Perdita che con una certa probabilità (per esempio 95%) non viene superata in un periodo; il CVaR è la media delle perdite oltre quella soglia." },
  { id: "momentum", label: "Momentum", match: ["momentum"], text: "Tendenza dei titoli saliti di più negli ultimi 12 mesi (escluso l'ultimo) a continuare per qualche mese. Funziona in media, con crolli improvvisi." },
  { id: "rsi", label: "RSI", match: ["rsi"], text: "Indicatore tecnico da 0 a 100: sopra 70 il titolo è salito molto di recente, sotto 30 è sceso molto. Da solo predice poco." },
  { id: "sma", label: "Media mobile", match: ["media mobile", "sma200", "sma 200", "sma50"], text: "Media dei prezzi delle ultime sedute (es. 200). Prezzo sopra la media a 200 = trend di fondo positivo." },
  { id: "pvalue", label: "Valore p", match: ["valore p", "p =", "p-value", "significativ"], text: "Probabilità di vedere un risultato così (o più estremo) per puro caso. Sotto 0,05 si dice 'significativo', ma con molte prove qualcosa lo è sempre: per questo si corregge (Holm)." },
  { id: "lookahead", label: "Sguardo al futuro", match: ["look-ahead", "sguardo al futuro", "noti alla data", "noto alla data"], text: "Errore di usare in una prova storica dati che allora non si conoscevano. La piattaforma usa solo i dati noti a ogni data." },
  { id: "survivor", label: "Distorsione di sopravvivenza", match: ["sopravvivenza", "universo storico"], text: "Provare una strategia solo sui titoli che esistono oggi la fa sembrare migliore: i falliti sono spariti. L'universo storico include i titoli usciti dall'indice." },
  { id: "ytm", label: "Rendimento a scadenza", match: ["rendimento a scadenza", "rendimento lordo"], text: "Rendimento annuo di un'obbligazione tenuta fino alla scadenza, con cedole e rimborso, al prezzo di oggi." },
  { id: "duration", label: "Duration", match: ["duration"], text: "Sensibilità del prezzo di un'obbligazione ai tassi: con duration 6, se i tassi salgono dell'1% il prezzo scende di circa il 6%." },
  { id: "rateo", label: "Rateo e tel quel", match: ["rateo", "tel quel"], text: "Il rateo è la parte di cedola maturata dall'ultimo pagamento: si paga al venditore. Prezzo tel quel = prezzo secco + rateo." },
  { id: "spread", label: "Spread", match: ["spread"], text: "Differenza di rendimento tra due titoli, per esempio BTP contro Bund o contro la curva AAA: il premio chiesto per il rischio in più." },
  { id: "bollo", label: "Imposta di bollo", match: ["bollo"], text: "0,2% all'anno sul valore di titoli e fondi (34,20 euro fissi sul conto corrente sopra 5.000 euro di giacenza media)." },
  { id: "zainetto", label: "Zainetto fiscale", match: ["zainetto", "minusvalenz"], text: "Le perdite realizzate (minusvalenze) si possono compensare con guadagni futuri entro 4 anni, ma non con i guadagni da ETF (redditi di capitale)." },
  { id: "ter", label: "TER", match: ["ter "], text: "Costo annuo di un ETF o fondo, già tolto dal suo valore. 0,2% su 10.000 euro = 20 euro l'anno." },
  { id: "ucits", label: "UCITS", match: ["ucits"], text: "Fondi ed ETF autorizzati nell'Unione Europea: sono quelli che un risparmiatore italiano può comprare (molti ETF americani no)." },
  { id: "acc", label: "Accumulazione / distribuzione", match: ["accumulazione", "distribuzione"], text: "Un ETF ad accumulazione reinveste i dividendi (niente tasse finché non vendi), uno a distribuzione li paga (tassati al 26%)." },
  { id: "pac", label: "PAC", match: ["pac"], text: "Piano di accumulo: investire una somma fissa a intervalli regolari, comprando di più quando i prezzi sono bassi." },
  { id: "montecarlo", label: "Monte Carlo", match: ["monte carlo"], text: "Migliaia di futuri simulati a caso con le caratteristiche dei mercati: danno la probabilità di raggiungere un obiettivo, non una previsione." },
  { id: "piotroski", label: "Piotroski F-score", match: ["piotroski"], text: "Nove controlli sui bilanci (redditività, debito, efficienza): 8-9 è un'azienda in miglioramento, 0-2 in peggioramento." },
  { id: "beneish", label: "Beneish M-score", match: ["beneish"], text: "Indicatore che segnala bilanci a rischio di manipolazione degli utili: sopra −1,78 merita un controllo, non è una prova." },
  { id: "insider", label: "Insider", match: ["insider"], text: "Dirigenti e consiglieri che comprano o vendono azioni della propria società. Gli acquisti dicono di più delle vendite (si vende per tanti motivi)." },
  { id: "benchmark", label: "Benchmark", match: ["benchmark", "riferimento"], text: "Il termine di paragone, di solito un indice o un ETF: una strategia vale se batte il benchmark dopo costi e tasse." },
  { id: "ribilanciamento", label: "Ribilanciamento", match: ["ribilanc"], text: "Riportare i pesi del portafoglio a quelli scelti, vendendo ciò che è salito di più o investendo i nuovi versamenti in ciò che è rimasto indietro." },
  { id: "correlazione", label: "Correlazione", match: ["correlazione"], text: "Quanto due serie si muovono insieme, da −1 (opposte) a 1 (identiche). Titoli poco correlati riducono il rischio del portafoglio." },
];

function normalize(s: string): string {
  return ` ${s.toLowerCase().replace(/\s+/g, " ")} `;
}

/** Termini del glossario che compaiono nel testo, nell'ordine del glossario. */
export function findTerms(text: string, glossary: Term[] = GLOSSARY): Term[] {
  const t = normalize(text);
  return glossary.filter((g) =>
    g.match.some((m) => {
      const needle = m.toLowerCase();
      // parole corte (es. "pac", "rsi"): solo come parola intera
      if (needle.trim().length <= 4) {
        const re = new RegExp(`[^a-zà-ù0-9]${needle.trim().replace(/[.*+?^${}()|[\]\\/]/g, "\\$&")}[^a-zà-ù0-9]`);
        return re.test(t);
      }
      return t.includes(needle);
    }),
  );
}
