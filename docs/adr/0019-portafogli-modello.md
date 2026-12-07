# ADR 0019: portafogli modello ricostruiti con il motore del backtest

- Stato: accettata (7 dicembre 2026), Fase 4.1
- Progetto della Fase 4 approvato dall'utente il 7 dicembre 2026 con i valori proposti.

## Contesto
La Fase 4 misura rischio, stress ed esposizioni di un portafoglio. Serve prima un
portafoglio affidabile: valore giornaliero in euro, posizioni e pesi effettivi a una
data, calcolati con i soli dati noti a ogni giorno, con costi, imposte, dividendi e
cambi. Il portafoglio reale non si importa (decisione del 6 dicembre 2026): solo
portafogli modello e simulati.

## Decisione
- **Descrizione in JSON** (`config/portafoglio_esempio.json`, pagina Portafogli,
  `iip portafoglio FILE`): `pesi` (quota del patrimonio per titolo, somma al massimo 1,
  il resto e' liquidita') oppure `quantita` (azioni comprate alla prima seduta e
  tenute). Benchmark = insieme di pesi (predefinito nell'esempio: 60% SPY + 40% EXSA).
- **Un solo motore di simulazione**: il portafoglio e' una strategia a pesi fissi
  data al motore del backtest (ADR 0016). Valgono quindi le stesse regole: decisione con
  la vista as-of, esecuzione alla seduta successiva, costi e imposte sulle transazioni
  datate, imposta sulle plusvalenze facoltativa, dividendi alla data di stacco, uscite
  dal listino, cambi BCE. Nessuna seconda implementazione da tenere allineata.
- **Ribilanciamento a soglia**: nuovo `drift_threshold` del motore. A ogni data di
  ribilanciamento (settimanale, mensile, trimestrale) si opera solo se almeno un peso
  si discosta dall'obiettivo di piu' di `soglia_scostamento` punti (predefinito 0,05);
  le date saltate sono contate. Nuova frequenza `nessuno` (solo la prima data), non
  ammessa nei backtest, dove esiste gia' la strategia `compra_e_tieni`.
- **Titoli non negoziabili** a una data (nessun prezzo negli ultimi 4 giorni, o fuori
  dall'universo noto): la loro quota resta in liquidita', con un avviso per titolo.
- **Quantita'**: il capitale iniziale e' il controvalore alla chiusura della prima
  seduta piu' i costi d'acquisto stimati; l'acquisto avviene alla seduta dopo, quindi
  le quantita' eseguite possono differire di poco (dichiarato).
- **Posizioni a fine periodo**: valore in valuta e in euro, peso effettivo e obiettivo,
  quantita' implicita (valore / ultima chiusura della fonte; con prezzi rettificati per
  gli split e' in azioni di oggi), costo fiscale e plus/minus latente.
- **Confidenza del portafoglio** = media della qualita' delle serie (ADR 0013) pesata per
  i pesi investiti; le posizioni sotto `confidenza_minima` sono elencate.
- **Esposizioni** per settore (dalla watchlist) e per valuta, liquidita' inclusa.
- Ogni ricostruzione e' registrata in `calc_run` (modello `portafoglio`) con la
  specifica e la data di conoscenza; API `POST/GET /api/v1/portfolio`.
- **Storico predefinito 10 anni** (`IIP_HISTORY_YEARS`, prima 5): con 5 anni lo stress
  test del 2020 resta fuori. Chi ha gia' un `.env` deve cambiarlo a mano.
- Le statistiche di un periodo con rendimenti tutti uguali (es. solo liquidita' a tasso
  zero) non sono definite: il motivo e' riportato invece di un errore.

## Conseguenze
- Una correzione al motore del backtest vale anche per i portafogli, e viceversa.
- Quote frazionarie e nessun arrotondamento ad azioni intere (come nel backtest).
- Le misure di rischio (4.2), gli stress test (4.3), la costruzione (4.4) e
  l'attribuzione (4.5) partiranno dalle posizioni e dalla serie in euro calcolate qui.
