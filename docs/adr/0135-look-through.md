# ADR 0135: Radiografia del portafoglio (look-through degli ETF)

- Stato: accettata
- Data: 2026-12-18

## Contesto

Chi possiede più ETF spesso possiede gli stessi titoli due o tre volte (Apple dentro IWDA,
dentro SPY, dentro QQQ). La checklist (area B) chiede una "radiografia" che apra gli ETF
nei titoli sottostanti. La composizione degli ETF non è in nessuna fonte gratuita che il
server raggiunge: i file iShares si scaricano dal sito dell'emittente, che dalla sandbox
di sviluppo non è raggiungibile.

## Decisione

- Endpoint senza stato `POST /api/v1/look-through`: l'utente manda le posizioni (ticker,
  valore in euro) e, per ogni ETF, il testo del file della composizione. Nulla viene salvato.
- `engines/look_through.py` (puro): `parse_holdings` legge il formato iShares (intestazione
  cercata nelle prime 40 righe, colonne in italiano o inglese, numeri con virgola o punto)
  e un formato semplice `ticker;nome;settore;paese;peso`; tiene tutte le righe, la liquidità
  finisce nel settore "Liquidità".
  `combine` somma l'esposizione per titolo, settore e paese, calcola i primi 10, l'indice
  di concentrazione HHI e i "titoli equivalenti" (1/HHI), la parte non attribuita (pesi
  sotto il 100%: liquidità, righe tolte) e la sovrapposizione tra ogni coppia di ETF
  (somma dei pesi minimi sui titoli comuni).
- Un'azione posseduta direttamente prende settore e paese dalla watchlist.
- Limiti: al massimo 200 posizioni, file fino a 3 milioni di caratteri.
- Pagina `/portafogli`: scheda "Radiografia del portafoglio" con righe modificabili e un
  campo file per ogni ETF.

## Conseguenze

- La composizione è quella del giorno del file: l'utente deve scaricarne uno recente.
- I ticker di borse diverse (per esempio "AAPL" e "APC") non vengono uniti: la radiografia
  li mostra separati.
- Formato iShares verificato solo su file di esempio costruiti a mano: da provare sul PC con
  un file vero.
