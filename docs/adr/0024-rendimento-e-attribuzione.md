# ADR 0024: rendimento e attribuzione del portafoglio

- Stato: accettata (8 dicembre 2026), Fase 4.5
- Dal progetto della Fase 4 (approvato il 7 dicembre 2026): TWR e MWR, Brinson-Fachler,
  attribuzione ai fattori Fama-French, effetto cambio; base euro.

## Contesto
Le fasi 4.1-4.4 dicono quanto ha reso e quanto rischia un portafoglio. Manca il
"perche'": quanto della differenza dal benchmark viene dalla scelta dei settori (o
delle aree), dei titoli, dal cambio euro-dollaro e dall'esposizione ai fattori noti.
Serve anche distinguere il rendimento della strategia da quello dell'investitore quando
ci sono versamenti e prelievi.

## Decisione
- **Versamenti e prelievi** (`versamenti` nel file del portafoglio, solo con `pesi`):
  importi in euro per data, spostati alla prima seduta dalla data in poi. Il motore del
  backtest li accredita in liquidita' all'inizio della seduta e la rende data di
  ribilanciamento (anche dentro la soglia di scostamento); lo stesso vale per il
  benchmark, che riceve gli stessi movimenti. Un prelievo oltre il patrimonio e' un
  errore.
- **Rendimenti giornalieri al netto dei movimenti** (`SimResult.returns`):
  (valore - movimento) / valore del giorno prima - 1. Tutte le statistiche (rendimento
  annuo, volatilita', drawdown, VaR) sono quindi ponderate nel tempo (TWR); l'indice di
  valore del backtest diventa il prodotto dei rendimenti. Senza movimenti nulla cambia.
- **MWR**: tasso interno di rendimento (anno di 365,25 giorni, Brent) dei flussi
  dell'investitore: capitale iniziale, movimenti, valore finale.
- **Brinson-Fachler** (1985), giornaliero, con i pesi in euro di chiusura del giorno
  prima registrati dal motore (`record_positions`) e i rendimenti totali in euro dei
  titoli; liquidita' come segmento. Segmenti = settori della watchlist se tutti i titoli
  di portafoglio e benchmark ne hanno uno, altrimenti aree valutarie (caso normale con
  benchmark di ETF). Collegamento sul periodo con Carino (1999): la somma degli effetti e'
  esattamente rendimento dei titoli del portafoglio - rendimento dei titoli del
  benchmark. La differenza rispetto allo scarto effettivo (TWR) - costi, imposte, uscite
  dal listino ed esecuzione - e' una riga a parte.
- **Effetto cambio**: per i titoli non in euro, peso x (rendimento in euro - rendimento
  locale), giornaliero e collegato con Carino; anche per il benchmark.
- **Fattori**: stessa regressione FF5 + momentum della Fase 4.3 (ADR 0022) ma sui
  rendimenti mensili realizzati del portafoglio (in dollari); contributo annuo di un
  fattore = beta x premio medio mensile x 12; il resto e' alfa. Regione: quella delle
  prove di stress (USA se almeno meta' dell'investito e' in dollari).
- Il risultato e' `attribuzione` nel calc_run (modello `portafoglio` v1.3) e la sezione
  "Rendimento e attribuzione" della pagina.

## Conseguenze
- Con un benchmark di ETF l'attribuzione e' per area valutaria: allocazione = quanto
  dollari contro euro, selezione = titoli scelti contro l'ETF dell'area.
- I contributi dei fattori sono medie aritmetiche, non composte: servono a confrontare
  le fonti, non a ricostruire il rendimento.
- Il backtest non cambia senza versamenti (test invariati).
- Riferimenti: Brinson e Fachler 1985; Carino 1999; Fama e French 2015; Carhart 1997.
