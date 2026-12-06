# ADR 0008: dati di mercato per la valutazione e registrazione dei calcoli

- Stato: accettata (6 dicembre 2026)

## Contesto
I motori della ADR 0007 ricevono gli input a mano. Per una valutazione ripetibile servono
prezzo, tasso privo di rischio, beta e cambi presi dal database, con le stesse regole
"as of" dei bilanci, e ogni calcolo deve restare consultabile.

## Decisione
- Nuovo livello di composizione `iip.analysis`: legge dal database e chiama i motori.
  Puo' importare `db` ed `engines`, non `jobs` ne' `api` (test di architettura).
- **Tasso privo di rischio nella valuta del bilancio**: USD = Treasury 10 anni (FRED DGS10,
  convenzione semestrale); EUR = curva BCE dei titoli AAA dell'area euro a 10 anni
  (nuovo adapter `ecb_yc`, capitalizzazione continua). Entrambi convertiti in rendimento annuo
  effettivo. Altre valute: la valutazione si ferma e lo dice.
- La curva BCE si considera nota a mezzogiorno di Francoforte del giorno successivo (regola
  prudenziale, `known_at_is_estimated`).
- **Prezzo**: ultima chiusura validata (concorde o da fonte singola, mai l'archivio non
  verificato) nota alla data, dalla fonte preferita del titolo. Se la valuta del prezzo e'
  diversa da quella del bilancio si converte al cambio BCE noto alla data.
- **Beta**: regressione dei rendimenti settimanali di 2 anni sull'indice o ETF di riferimento
  del titolo (campo `benchmark` della watchlist), prezzi rettificati per split, rettifica di
  Blume. Senza indice o con dati insufficienti: beta 1 come ipotesi dichiarata e avviso.
- **Costo del debito**: oneri finanziari / debito medio se tra rf e rf + 15%; altrimenti
  rf + 2% come ipotesi. **Aliquota**: mediana storica effettiva, altrimenti 25% come ipotesi.
  **Premio per il rischio azionario**: 5% come ipotesi, modificabile (`IIP_EQUITY_RISK_PREMIUM`).
- **Scenari di partenza** da regole fisse sui dati storici (`engines/valuation/defaults.py`),
  con la motivazione scritta in ogni scenario. Sono un punto di partenza da rivedere.
- Ogni valutazione viene salvata in `calc_run` con parametri, impronta SHA-256 degli input
  e risultato completo.

## Conseguenze
`iip valuta TITOLO` produce una valutazione ripetibile e verificabile. La qualita' dipende
dall'indice di riferimento scelto e dalla prima verifica delle fonti reali (rettifica dei
prezzi Stooq ancora da confermare: con rettifica sconosciuta il beta non si stima).
