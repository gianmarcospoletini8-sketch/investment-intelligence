# ADR 0095 — Confronto affiancato

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0084 (confronto ragionato)

## Contesto

La checklist (N8) chiede di mettere da 2 a 4 titoli o ETF uno accanto all'altro sugli
stessi indicatori. Il confronto ragionato (ADR 0084) lavora solo su due titoli con scheda.

## Decisione

- `GET /api/v1/side-by-side?ids=A,B,C` e sezione "Affiancati" in cima alla pagina
  `/confronto`, per qualsiasi strumento con prezzi (titoli, ETF, indici).
- Python (`engines/side_by_side.py`) calcola su livelli con dividendi, nella valuta di
  ciascuno: rendimento a 1 anno e medio annuo a 3 e 5 anni (solo se la storia arriva a
  quella data, con 10 giorni di tolleranza), volatilita' dell'ultimo anno, perdita massima
  degli ultimi 5 anni, correlazioni dei rendimenti giornalieri sugli ultimi 252 giorni in
  comune.
- Per i titoli valutati aggiunge dall'ultima scheda: giudizio, zona, pilastri, distanza dal
  Base, P/E, rendimento FCF, ROIC, margine operativo, debito netto su EBITDA.
- Nessuna AI e nessun "vincitore": per scegliere tra due titoli c'e' gia' il confronto
  ragionato.

## Conseguenze

- Strumenti in valute diverse non si convertono: la nota lo dice.
