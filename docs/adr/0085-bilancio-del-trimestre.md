# ADR 0085 — Bilancio del trimestre personale

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0028 (diario e portafoglio simulato), ADR 0054 (errori ricorrenti), ADR 0084

## Contesto

La checklist (N6) chiede, ogni trimestre, una rilettura del diario e dei risultati: cosa ha
funzionato, cosa no, con circa 0,20 $ di AI a trimestre.

## Decisione

- Python (`engines/paper/quarter.py`, `analysis/quarter.py`) calcola per un trimestre
  solare (di default l'ultimo chiuso; si puo' scorrere avanti e indietro, quello in corso
  arriva fino a oggi): rendimento del portafoglio simulato e del suo benchmark dalla curva
  (ultimo valore prima del trimestre contro l'ultimo dentro), ordini eseguiti, acquisti,
  vendite, realizzato e costi; voci del diario per tipo e decisioni per azione; esito di
  ogni decisione = rendimento del titolo meno benchmark dal giorno della decisione a fine
  trimestre; le 3 migliori e peggiori; quante "compro"/"vendo" sono andate nella direzione
  giusta (compro sopra il benchmark, vendo sotto); abitudini trovate dagli errori
  ricorrenti (ADR 0054, su tutto il diario).
- Claude (modello delle analisi di routine, Sonnet, istruzioni B1) rilegge su richiesta:
  sintesi, cosa ha funzionato, cosa no, una regola di comportamento per il trimestre dopo.
  Tono neutro, niente titoli da comprare, deve dire se il campione e' piccolo. Stesso
  schema di ADR 0084 (`ai/one_shot.py`): riuso, limite mensile, verifica dei numeri; tipo
  `bilancio` in `ai_comment`, soggetto `BILANCIO:<anno>-T<n>`.
- API `GET /api/v1/journal/quarter?anno=&trimestre=` e `POST /api/v1/journal/quarter/explain`;
  riquadro "Bilancio del trimestre" nella pagina Diario.

## Conseguenze

- Costo circa 0,02-0,03 $ per rilettura: molto sotto la stima della checklist.
- Senza ordini ne' voci del diario nel trimestre la rilettura AI non parte.
- Nessun avviso Telegram dedicato: il bilancio si apre dal Diario quando serve.
