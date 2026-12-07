# ADR 0014: analisi tecnica con le convenzioni degli autori e periodo di assestamento

- Stato: accettata (7 dicembre 2026), Fase 3.2

## Contesto
Gli stessi indicatori danno numeri diversi da una piattaforma all'altra per differenze di
convenzione (EMA o media di Wilder nell'RSI, deviazione standard campionaria o della
popolazione nelle Bande di Bollinger, seme delle medie esponenziali). Un valore calcolato
con poche sedute dipende dal punto di partenza. Un segnale calcolato sulla chiusura non
e' eseguibile alla stessa chiusura.

## Decisione
- Nuovo pacchetto `iip.engines.technical`: funzioni pure NumPy (`indicators.py`) e calcolo
  completo con metadati (`analysis.py`). Prezzi: OHLCV rettificati per split dalla serie
  as-of (ADR 0013), con il volume moltiplicato per lo stesso rapporto.
- Convenzioni degli autori: EMA con alfa 2/(n+1) e seme = media semplice (Appel); RSI, ATR,
  ADX con media di Wilder (alfa 1/n); Bollinger con deviazione della popolazione; stocastico
  lento 14-3-3 (Lane); OBV interrotto da un volume mancante.
- Ogni indicatore dichiara prima seduta valida, **assestamento** (3 x n sedute per medie
  esponenziali e di Wilder; n per le medie semplici) e riferimento. Lo screener usera' solo
  valori stabili.
- Regola dei tempi scritta nel risultato: un valore della chiusura di t e' utilizzabile da t+1.
- Forza relativa solo con benchmark nella stessa valuta (il cambio non si mescola).
- Test: esempio pubblicato StockCharts dell'RSI (scarti < 0,1 per gli arrotondamenti del
  foglio) e valore esatto di un'implementazione indipendente in q/kdb+ (70,46414); confronto
  con pandas per EMA, Wilder, SMA, Bollinger, volatilita', stocastico; proprieta' (intervalli,
  serie costanti, trend) e nessuna dipendenza dai dati successivi (Hypothesis).
- Comando `iip tecnica`, endpoint `GET /api/v1/instruments/{id}/technical`, sezione
  "Analisi tecnica" nella pagina del titolo.

## Conseguenze
Gli indicatori descrivono il prezzo e non producono raccomandazioni: le soglie (es. RSI
30/70) sono mostrate come riferimento, l'uso nei segnali arriva con il backtest (3.4).
Con prezzi senza massimi e minimi (alcune fonti) ATR, ADX e stocastico restano vuoti con il
motivo.
