# ADR 0002: tracciabilita' obbligatoria e storico bitemporale

- Stato: accettata (6 dicembre 2026)

## Contesto
Principi del progetto: nessun dato inventato, ogni dato con fonte, data, valuta, periodo e
natura; backtest senza look-ahead bias.

## Decisione
1. Ogni valore e' un "fatto" con metadati obbligatori, imposti due volte: dai modelli
   Pydantic e dai vincoli del database (NOT NULL, CHECK, chiavi esterne).
2. Ogni fatto ha due tempi: il periodo a cui si riferisce e `known_at`, il momento da cui
   era pubblico. Le tabelle sono di sola aggiunta: una revisione o una riesposizione e' una
   nuova riga, mai una modifica.
3. Il backtest legge solo tramite la vista "as of" (`known_at <= t`).

## Conseguenze
Lo storico cresce (ogni versione resta), ma ogni risultato passato e' riproducibile e le
riesposizioni di bilancio sono visibili. Un valore senza fonte non puo' essere salvato.
