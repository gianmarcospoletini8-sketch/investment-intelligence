# ADR 0022: prove di stress, sensibilita' ed esposizioni del portafoglio

- Stato: accettata (8 dicembre 2026), Fase 4.3
- Valori dal progetto della Fase 4 (approvato il 7 dicembre 2026): crisi 2008, 2020,
  2022; shock ipotetici mercato -20%, euro/dollaro +-10%, tassi +100 punti base;
  soglie indicative 10% per titolo e 30% per settore.

## Contesto
VaR ed Expected Shortfall (ADR 0021) guardano gli ultimi due anni: non dicono cosa
succede in una crisi che la finestra non contiene, ne' da quali rischi comuni (mercato,
cambio, tassi, fattori) dipende il portafoglio. Servono numeri con l'ipotesi scritta.

## Decisione
- Nuovo modulo puro `engines.portfolio.stress`, calcolato sui **pesi di fine periodo**
  (il portafoglio di oggi) e sui rendimenti totali in euro dell'ADR 0021.
- **Crisi passate**: rendimento in euro di ogni titolo dalla chiusura del picco a quella
  del minimo del S&P 500 (2007-10-09 / 2009-03-09, 2020-02-19 / 2020-03-23,
  2022-01-03 / 2022-10-12, 2025-04-02 / 2025-04-08), pesato con i pesi di oggi. Prezzo
  usato = ultimo entro 7 giorni prima di ciascuna data. Un titolo senza prezzi resta
  fuori e si dichiara la **copertura** (quota dell'investito con dati); con copertura
  zero lo scenario non si calcola, con il motivo. Stesso calcolo per il benchmark.
  Crisi aggiuntive nel blocco `stress.scenari` del file del portafoglio.
- **Mercato**: beta di ogni titolo verso il benchmark del portafoglio su rendimenti
  settimanali in euro degli ultimi 2 anni (settimane ISO, minimo 52); effetto =
  peso x beta x shock.
- **Cambio**: l'euro si muove di +-x contro tutte le altre valute, prezzi locali
  invariati: un titolo in valuta estera vale `1/(1+x) - 1` in euro. Nessun effetto di
  secondo ordine (es. esportatori europei).
- **Tassi**: sensibilita' di ogni titolo alle variazioni settimanali del rendimento
  decennale della sua valuta (FRED DGS10 per USD, curva BCE AAA 10 anni per EUR),
  stessa finestra; effetto = sensibilita' x shock. Segnata come stima di bassa
  affidabilita', con errori standard e l'elenco dei titoli con |t| < 2.
- **Esposizioni**: paese (campo `country` della watchlist, altrimenti prime due lettere
  dell'ISIN, altrimenti US per un emittente SEC in dollari) accanto a settore e valuta;
  concentrazione (Herfindahl sui pesi dell'investito, numero effettivo di titoli, prime
  tre posizioni, titoli e settori oltre le soglie indicative); beta ai fattori
  Fama-French 5 + momentum del portafoglio di oggi, su rendimenti mensili fino a 10
  anni convertiti in dollari (come per i titoli, ADR 0015), regione USA se i titoli in
  dollari pesano almeno meta' dell'investito, altrimenti Europa (`stress.regione_fattori`
  per sceglierla).
- I dati delle prove di stress si caricano a parte con storia lunga (fino a ~10 anni e
  alle date delle crisi indicate), senza cambiare la ricostruzione del portafoglio.
- Risultato in `stress` / `stress_reason` del calcolo `portafoglio` (versione 1.1),
  registrato in `calc_run`; nessuna nuova tabella ne' nuova fonte.

## Conseguenze
- Con `IIP_HISTORY_YEARS=10` lo scenario 2008 resta non calcolabile (servono prezzi dal
  2007): la pagina lo dice. Gli altri tre sono coperti per i titoli quotati allora.
- Gli scenari ipotetici sono lineari (beta e sensibilita' costanti): in una crisi vera
  le correlazioni salgono e le perdite di solito superano la stima. Le crisi passate
  servono anche a mostrarlo.
- Il legame azioni-tassi cambia segno nel tempo (2022 diverso dal 2010-2020): lo
  scenario sui tassi va letto come indicazione, non come misura.
- Le soglie di concentrazione sono solo segnali: i vincoli veri arrivano con la
  costruzione del portafoglio (Fase 4.4).
