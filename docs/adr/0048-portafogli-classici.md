# ADR 0048 — Portafogli classici di confronto nella taratura

Stato: accettata (checklist N2 "Portafogli classici di confronto", 12 dicembre 2026)

## Contesto

Le strategie si confrontavano con l'S&P 500, il FTSE All-World e i pesi uguali. Mancavano
i portafogli "da manuale" che un investitore prudente userebbe al posto di una strategia.

## Decisione

Tre portafogli a pesi fissi nella simulazione della taratura, con le stesse regole di costi
e imposte (ADR 0042), ribilanciati quando un peso si sposta di oltre 5 punti:

- **60/40**: 60% FTSE All-World (VWRL), 40% Treasury 7-10 anni (IEF);
- **permanente** (Harry Browne): 25% azioni USA (SPY), 25% Treasury (IEF, al posto dei
  titoli a lungo termine che non abbiamo), 25% oro (GLD), 25% liquidita' al tasso BCE;
- **tre fondi**: 50% azioni USA (SPY), 30% azioni europee (EXSA), 20% Treasury (IEF).

Compaiono solo se tutti gli ETF hanno prezzi dall'inizio del periodo. Sono confronti, non
prove (non entrano nel contatore, ADR 0043), ma entrano nella distribuzione dei risultati.

## Conseguenze

- Nessuna regola di acquisto cambia. Con l'universo storico (dal 2010) tutti gli ETF
  usati hanno la storia completa; con la watchlist sola VWRL puo' mancare all'inizio.
