# ADR 0094 — Pagina "Oggi"

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0052 (notizie e movimenti anomali), ADR 0083 (cosa mi sono perso)

## Contesto

La checklist (N8) chiede una pagina che in 30 secondi dica cosa e' cambiato da ieri:
prezzi, segnali, avvisi, notizie. Le informazioni esistono gia', ma sparse in molte pagine.

## Decisione

- `GET /api/v1/today` e pagina `/oggi` (secondo link in alto), senza AI e senza nuovi
  calcoli: riusa "cosa mi sono perso" (ADR 0083) con ieri a quest'ora come ultima visita,
  e il riepilogo delle notizie (ADR 0052) sull'ultimo giorno.
- Movimenti: per mercato (SPY, EXSA), posizioni simulate e titoli si usa l'ultima seduta;
  se da ieri ci sono state piu' sedute nuove, il movimento copre tutte. Per questo
  `engines/absence.change` ha l'opzione `last_session`: se dopo la data non c'e' ancora una
  seduta nuova (i prezzi di oggi arrivano col lavoro notturno), confronta l'ultima seduta
  con la precedente.
- Sezioni: mercato e posizioni (con i 5 movimenti maggiori e quelli insoliti secondo il
  modello delle notizie), giudizi delle schede cambiati e schede nuove, avvisi delle ultime
  24 ore, notizie rilevanti (comunicati ufficiali o notizie giudicate dall'AI rilevanti
  sulla societa'), risultati trimestrali dei prossimi 7 giorni. Le sezioni vuote non si
  vedono.

## Conseguenze

- Costo zero: nessuna chiamata AI.
- La pagina e' lenta quanto il riepilogo delle notizie (un passaggio per titolo).
