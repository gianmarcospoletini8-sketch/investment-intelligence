# ADR 0073 — Concorrenti automatici

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0007 (multipli), ADR 0032 (universo storico)

## Contesto

La checklist (N4) chiede di trovare da soli i concorrenti di un titolo: oggi il confronto per
multipli funziona solo se nella watchlist sono scritti a mano i "peers".

## Decisione

- Nuova fonte ufficiale `sec_profile`: dal file `submissions` della SEC nome e codice di
  settore SIC di ogni societa' della watchlist e dell'universo storico (circa 340 richieste la
  prima volta, poi solo le mancanti o vecchie di oltre un anno). Migrazione 0020, tabella
  `company_profile` (solo aggiunta, vista "as of").
- Motore `engines/peers.py` (modello 1.0): candidati con almeno le prime 2 cifre SIC uguali,
  ordinati per cifre in comune (4, 3, 2), poi per vicinanza dei ricavi (logaritmo) e del
  margine lordo; esclusi quelli con ricavi oltre 20 volte o sotto 1/20. Al massimo 6.
- API `GET /instruments/{id}/peers`, elenco nella scheda "Confronto con i concorrenti".
- Il confronto per multipli della pagina usa i primi 5 automatici quando la watchlist non ne
  indica. La scheda di decisione continua a usare solo quelli scelti a mano (nessun cambio
  nei commenti AI).
- Job notturno `profiles`, comando `iip anagrafiche`.

## Conseguenze

- Il codice SIC e' grossolano per i gruppi diversificati: i suggerimenti vanno guardati.
- Le societa' europee senza depositi SEC non hanno codice SIC e restano senza suggerimenti.
