# ADR 0065 — Revisione di fine anno

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0039 (fiscalita'), ADR 0047 (minusvalenze in scadenza), ADR 0028 (diario)

## Contesto

La checklist (N3) chiede una lista guidata di dicembre: ribilanciamento, minusvalenze in
scadenza, obiettivi, IVAFE.

## Decisione

- `analysis/year_end.review` mette insieme calcoli gia' presenti, senza AI. Ogni voce e'
  "da fare", "a posto" o "promemoria" e ha un link alla pagina giusta:
  - minusvalenze dello zainetto che scadono il 31 dicembre, con le plusvalenze latenti
    utilizzabili;
  - posizioni del simulato oltre i limiti per titolo o settore, ricordando che i versamenti
    riequilibrano senza vendere;
  - bollo (regime amministrato) oppure IVAFE con quadri RW e RT (regime dichiarativo);
  - revisioni del diario da scrivere e tesi rotte;
  - promemoria fissi: obiettivi e fondo di emergenza, errori ricorrenti, taratura.
- A dicembre (ora di Roma) un avviso Telegram `fine_anno`, una volta l'anno, con le voci da
  fare.
- API `GET /year-end`, pagina "Fine anno". Le spunte restano nel browser.

## Conseguenze

- I calcoli riguardano il portafoglio simulato e lo zainetto scritto nelle impostazioni: per
  il portafoglio reale vale l'estratto della banca.
