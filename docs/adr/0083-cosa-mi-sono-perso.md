# ADR 0083 — Cosa mi sono perso

- Stato: accettata
- Data: 2026-12-17

## Contesto

Dopo qualche giorno senza aprire la piattaforma bisogna girare molte pagine per capire cosa e'
cambiato. La checklist (N6) chiede un riassunto delle novita' al ritorno, con un costo AI
sotto 0,50 $ al mese.

## Decisione

- La data dell'ultima visita e' salvata nel browser (localStorage `iip_ultima_visita`): la
  piattaforma e' personale e non ha utenti. Si aggiorna da sola se l'assenza e' sotto i 3
  giorni, altrimenti solo quando premi "Ho letto", cosi' ricaricare la pagina non fa perdere
  il riassunto.
- Python (`engines/absence.py`, `analysis/absence.py`) calcola, dall'ultima chiusura prima
  della visita all'ultima disponibile: rendimento con dividendi di SPY ed EXSA, delle
  posizioni del portafoglio simulato e di tutti i titoli valutabili della watchlist; giudizi
  e zone delle schede cambiati (ultima scheda prima della visita contro l'ultima di oggi);
  schede nuove; avvisi notturni del periodo per tipo. Ordine: posizioni, giudizi, movimenti
  maggiori (5), avvisi (10).
- API `GET /api/v1/absence?dal=...` e `POST /api/v1/absence/explain {dal}`; riquadro in
  cima alla pagina iniziale.
- Riassunto AI solo su richiesta: Claude Haiku, effort basso, senza ragionamento, massimo
  quattro frasi (istruzioni A1). Riceve solo numeri gia' formattati; ogni numero del testo
  deve comparire nei dati (verifica di ADR 0081), altrimenti il testo non viene mostrato
  (stato `partial`). Salvato in `ai_comment` con tipo `assenza` (migrazione 0022) e
  soggetto `ASSENZA`; stessi numeri = testo riusato senza nuova chiamata. Rispetta il
  limite mensile.

## Conseguenze

- Costo: circa 2.000 token per riassunto, meno di un centesimo; con poche assenze al mese
  resta molto sotto 0,50 $.
- Su un altro browser o dopo aver cancellato i dati del sito la data riparte da oggi.
- Nessuna previsione e nessun consiglio: il testo descrive solo cosa e' cambiato.
