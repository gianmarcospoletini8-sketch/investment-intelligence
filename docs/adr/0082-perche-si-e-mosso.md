# ADR 0082 — Perché si è mosso

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0036 (impatto delle notizie), ADR 0081 (verifica dei numeri dell'AI)

## Contesto

La checklist (N6) chiede di dividere il movimento di un titolo in parte dovuta al mercato,
al settore e al titolo stesso: Python calcola, Claude scrive due righe.

## Decisione

- Motore `engines/news/why_moved.py` (modello 1.0): regressione sui rendimenti giornalieri
  (con dividendi) dei 250 giorni prima, r = a + b_m x mercato + b_s x settore "puro" (la
  parte del settore non spiegata dal mercato). Per l'ultimo giorno, 5 e 21 giorni:
  movimento, parte del mercato, del settore, del titolo (il resto), z della parte propria
  rispetto alla sua oscillazione normale (insolito se |z| >= 2), causa principale.
- Mercato: il benchmark della watchlist, altrimenti SPY (USA) o EXSA (Europa). Settore: ETF
  settoriale SPDR dal settore della watchlist (anche per i titoli europei, come
  approssimazione). Gli 11 ETF settoriali entrano nell'aggiornamento notturno Yahoo
  `universe_prices`.
- Commento su richiesta (pulsante "Spiegalo"): Claude Haiku riceve i numeri gia' formattati
  e i titoli delle notizie del periodo, scrive al massimo due frasi; se un numero non
  compare nei dati il testo non viene mostrato (ADR 0081). Stessi dati = testo riusato,
  nessuna nuova chiamata. Migrazione 0022: tipi `movimento`, `assenza`, `confronto`,
  `bilancio` in ai_comment (questi ultimi per le prossime voci N6).
- API `GET /instruments/{id}/why-moved` e `POST .../why-moved/explain`, sezione nella pagina
  del titolo.

## Conseguenze

- Costo: circa 0,001 $ a commento con Haiku.
- Per i titoli europei il settore USA e' solo un'approssimazione, ed e' scritto nella nota.
