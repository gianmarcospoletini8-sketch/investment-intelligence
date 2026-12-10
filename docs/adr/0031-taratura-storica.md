# ADR 0031 — Taratura storica delle regole di acquisto

Stato: accettata, Fase 5

## Contesto

Con le regole dell'ADR 0030, il 9 dicembre 2026 nessuno dei 16 titoli della watchlist era
sotto il prezzo di ingresso (il piu' vicino, COP, il 39% sopra): il software diceva
"Non comprare" per tutti. Il prezzo di ingresso somma due prudenze (DCF Base spesso sotto
il mercato e margine di sicurezza del 20-40%). Prima di cambiare le soglie l'utente ha
scelto di misurare.

## Decisione

- `analysis/calibration.py` rigioca `run_decisions` a ogni fine mese degli ultimi N anni
  (5 se non indicato, massimo 10), con i soli dati noti allora, dentro un punto di
  salvataggio del database poi annullato: nessuna scheda, valutazione o calcolo del passato
  resta salvato. Si salva un solo `calc_run` con modello `taratura`.
- L'azione e' quella del piano (ADR 0030) con prezzo di ingresso calcolato, senza
  portafoglio.
- L'esito si misura con i prezzi di oggi: rendimento totale a 12 mesi (365 giorni) del
  titolo e differenza con il suo `benchmark` della watchlist, ognuno nella sua valuta.
- `engines/decision/calibration.py` (puro) calcola: azioni per anno e per titolo,
  quantili della distanza dall'ingresso, esito per azione, scenari "e se l'ingresso fosse
  piu' alto di 10/20/30/40 punti" (stesse regole di qualita' e confidenza), correlazione
  di Spearman tra distanza ed eccesso di rendimento, conclusioni in parole semplici.
- Si lancia da `iip taratura [--anni N]`, da `POST /api/v1/calibration` (in background,
  con avanzamento) e dalla pagina Taratura.

## Conseguenze

- Le soglie si scelgono poi con i numeri della taratura (prossimo passo), non a occhio.
- Limiti dichiarati in pagina: universo di oggi (bias di sopravvivenza), osservazioni
  mensili sovrapposte sui 12 mesi (non indipendenti), pochi titoli; il punteggio di prezzo
  del passato non ha lo sconto DCF salvato (non entra nell'azione).
- Tempo: ogni mese ricalcola tutte le valutazioni; alcuni minuti sul PC.
