# ADR 0070 — Pagella dell'allocazione del capitale

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0007 (bilanci normalizzati), ADR 0066 (stock option), ADR 0068 (stabilita')

## Contesto

La checklist (N4) chiede un giudizio su come la direzione usa la cassa: investimenti,
acquisizioni, dividendi, riacquisti, debito, e con che risultato.

## Decisione

- Nuova voce dichiarata `acquisitions` (us-gaap:PaymentsToAcquireBusinessesNetOfCashAcquired,
  ifrs-full:CashFlowsUsedInObtainingControlOfSubsidiaries...).
- Funzione pura `engines/fundamentals/allocation.py` (modello 1.0) sugli ultimi 10 esercizi
  (almeno 3): somme dei flussi dopo il primo anno, quota di ogni impiego, variazione di debito
  e cassa, stock option.
- Tre voti con regole scritte:
  - reinvestimento: NOPAT in piu' / capitale investito in piu' tra primo e ultimo anno
    (A da 15%, B da 10%, C da 5%, sotto D; non valutato se il capitale non e' cresciuto);
  - azioni: variazione annua delle azioni diluite (A calo da 2%, B calo, C fino a +1%, D oltre);
  - finanziamento: dividendi + riacquisti / flusso di cassa libero (A fino al 100%, B 125%,
    C 175%, oltre o con flusso negativo D).
- Voto complessivo = media dei voti disponibili (A da 3,5 punti, B da 2,5, C da 1,75).
- Chiave `allocazione` nella risposta di `/instruments/{id}/fundamentals`, scheda sotto la
  stabilita' della redditivita'. Scheda di decisione invariata.

## Conseguenze

- Le acquisizioni pagate in azioni non compaiono tra i flussi: si vedono solo nell'aumento
  delle azioni.
- Il rendimento del capitale aggiunto e' sensibile al primo e all'ultimo anno scelti.
