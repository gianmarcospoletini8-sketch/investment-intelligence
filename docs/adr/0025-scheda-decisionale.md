# ADR 0025: scheda decisionale e storico delle valutazioni

- Stato: accettata (9 dicembre 2026), Fase 5.1
- Dal progetto della Fase 5 "Decidere meglio" (approvato il 9 dicembre 2026 con le scelte
  predefinite): pilastri, zone di prezzo, prezzo di ingresso, confidenza, storico.

## Contesto
Le Fasi 1-4 producono valutazioni, punteggi, misure di rischio e portafogli, ma ogni
risultato sta in una pagina diversa e nessuno risponde alla domanda pratica: "a che
prezzo questo titolo diventa un buon acquisto, e quanto mi fido della risposta?". Serve
anche ricordare come la valutazione e' cambiata nel tempo, per distinguere un titolo
diventato caro da una stima sbagliata. Tutto deve restare Python (nessuna AI) e
funzionare anche con centinaia di titoli.

## Decisione
- **Nuovo motore puro** `engines/decision` (pilastri, zone, margine, confidenza,
  giudizio; misure di rischio del titolo; scomposizione delle variazioni) e
  composizione `analysis/decision.py`, che riusa senza duplicarli la valutazione
  (`run_valuation`), i multipli (`run_comparables`) e campi e punteggi dello screener
  (`snapshot`, `compute_scores`).
- **Pilastri 0-100** = percentile della normale del punteggio z nel settore (o
  nell'universo con meno di 5 titoli nel settore): qualita' (punteggio "qualita'" dello
  screener: ROIC, stabilita' dei margini, leva), prezzo ("convenienza": rendimento di
  utili e cassa, sconto sul DCF, utili rispetto alla storia), rischio (volatilita' a un
  anno, perdita massima, beta, leva; alto = rischio basso), contesto (momentum 12-1, solo
  informativo). Livelli: alto da 60, medio da 40. ROIC sotto il WACC = qualita' bassa.
  Ancora assoluta (modello 1.1): ROIC - WACC >= 25 punti = alta, >= 10 punti = almeno
  media, perche' il solo confronto tra pochi titoli forti declassava aziende eccellenti.
- **Valore di riferimento**: DCF Base (con Bear e Bull); se il DCF manca o non e'
  positivo, mediana dei valori impliciti dai multipli (Q1 e Q3 come Bear e Bull).
- **Prezzo di ingresso** = Base x (1 - margine); margine 20/30/40% per qualita'
  alta/media/bassa (40% se non nota), +5 punti se Bull > 2 x Bear (o Bear <= 0), +5 punti
  se DCF e multipli distano oltre il 40%.
- **Zone**: sotto il Bear, zona di ingresso, sconto modesto, prezzo pieno, sopra il Bull;
  **giudizio** dalla tabella 3 x 3 qualita' x zona del progetto. "Non valutabile" se manca
  il valore di riferimento o la qualita', o se la confidenza e' sotto 0,30.
- **Confidenza** = min(qualita' dei prezzi, qualita' del bilancio) x 0,85 per ciascuna
  di: DCF e multipli in disaccordo, Bull oltre il doppio del Bear, valore dai multipli.
  Alta da 0,75, media da 0,50. Soglia di non valutabilita' 0,30 invece di 0,35 (lo
  screener): i titoli europei partono da circa 0,39 per la fonte unica dei prezzi e con
  0,35 bastava una riduzione per toglierli tutti.
- **Storico**: tabella `decision_snapshot` (migrazione 0006, solo aggiunta, come
  calc_run) con la scheda e la base e le ipotesi dello scenario Base. Si salva una riga
  solo quando l'impronta della scheda cambia. Ogni ricalcolo resta anche in `calc_run`
  (modello `decisione`).
- **Scomposizione delle variazioni** del valore Base tra due schede DCF: sostituzione
  successiva di dati di partenza, crescita, margini, WACC, altre ipotesi; la somma e'
  esattamente la variazione. L'ordine fisso e' una convenzione (con un altro ordine i
  contributi cambiano un poco).
- **Quando**: job notturno `decisions` dopo prezzi, bilanci e tassi; comando
  `iip decisione`; API `GET/POST /api/v1/decisions`,
  `GET /api/v1/instruments/{id}/decision-history`; pagina "Decisioni" e sezione nella
  pagina del titolo.

## Conseguenze
- Ogni notte si salva una valutazione DCF e un confronto multipli per titolo in
  `calc_run` (alcune decine di righe al giorno con 16 titoli; con 500 titoli il volume
  va ricontrollato nella Fase 6).
- I pilastri sono relativi alla watchlist: con pochi titoli per settore il confronto e'
  sull'intero universo, e lo si dice (`compared_with`).
- La scheda e' la base dei passi successivi: prezzo di ingresso personale e dimensione
  (5.2), alert su zona e giudizio (5.3), diario (5.4), commento AI che parte dalla scheda
  e salta la chiamata se l'impronta non cambia (5.5).
