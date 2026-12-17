# ADR 0043 — Contatore delle prove, Sharpe sgonfiato e prova su dati mai visti

Stato: accettata (checklist N1 "Contatore dei tentativi" e "Prova su dati mai visti",
12 dicembre 2026)

## Contesto

Ogni taratura simula decine di combinazioni (4 segnali x 4 regole di vendita x modi per i
soldi non usati, varianti del modello ETF, 8 strategie a pesi) e la rifacciamo dopo ogni
cambio di regole. Con tante prove la migliore batte l'S&P 500 anche per puro caso. Il
backtest della Fase 3 corregge gia' per questo (Sharpe deflazionato, PBO), la taratura no.

## Decisione

- Ogni combinazione simulata in una taratura salvata conta come prova, identificata da
  "versione della simulazione : chiave" (la stessa combinazione rifatta con le stesse regole
  non conta due volte; con regole nuove si'). Il conteggio si ricava dalle tarature gia'
  salvate in `calc_run`, anche quelle precedenti a questa decisione. Indici, ETF singoli e
  pesi uguali sono confronti, non prove.
- Per ogni prova (`engines/decision/trials.py`): rendimenti mensili in eccesso sull'S&P 500
  comprato e tenuto (stesse imposte, ADR 0042), Sharpe dell'eccesso e **Sharpe
  deflazionato** (Bailey e Lopez de Prado 2014, `engines/backtest/overfit.py`) con N = tutte
  le prove registrate e la varianza degli Sharpe di questa taratura. Servono almeno 24 mesi.
- Pagina Taratura: riquadro "Contatore delle prove" e colonna "Batte l'indice per merito"
  nelle tabelle; la migliore "regge" da 0,95 in su. Anche nel testo di `iip taratura`.

- **Prova su dati mai visti** (`out_of_sample`): si sceglie la combinazione migliore
  guardando solo la prima meta' del periodo (con l'universo storico a 16 anni circa
  2010-2018) e la si giudica sulla seconda (circa 2018-2026): rendimento, posto in
  classifica, confronto con l'S&P 500; lo stesso per le prime cinque, e correlazione di
  rango tra le due meta' (vicina a zero = la classifica non si ripete). Riquadro nella
  pagina Taratura e riga nel testo di `iip taratura`. Le regole restano quelle di oggi:
  non si ricalibrano le soglie sulla prima meta', quindi e' un controllo della scelta tra
  combinazioni, non dei loro parametri.

## Conseguenze

- Il numero di prove cresce a ogni taratura con regole nuove: la soglia sale e una
  strategia deve battere l'indice con piu' margine per essere promossa.
- Le prove fatte fuori dalla taratura (idee scartate a voce, backtest della Fase 3) non sono
  contate: il conteggio e' un minimo.
