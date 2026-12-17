# ADR 0071 — Scadenze del debito

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0007 (bilanci normalizzati), ADR 0070 (allocazione del capitale)

## Contesto

La checklist (N4) chiede quanto debito scade nei prossimi anni e se la societa' puo'
rimborsarlo senza rifinanziarsi a tassi piu' alti.

## Decisione

- Sei nuove voci dichiarate (istante di fine esercizio) dalla nota al bilancio US-GAAP:
  `LongTermDebtMaturitiesRepaymentsOfPrincipal` entro 12 mesi, anni 2-5 e oltre 5.
- Funzione pura `engines/fundamentals/debt_maturity.py` (modello 1.0) sull'ultimo esercizio
  che le riporta:
  - livello basso se le scadenze dei prossimi due anni sono coperte da cassa + un anno di flusso
    di cassa libero; medio se da cassa + due anni; altrimenti alto;
  - "muro": un anno entro i cinque con oltre il 25% delle scadenze;
  - costo medio del debito = interessi / debito totale.
- Chiave `scadenze_debito` in `/instruments/{id}/fundamentals`, scheda nella pagina del titolo.

## Conseguenze

- Le societa' IFRS non hanno un concetto standard per le scadenze: restano "non valutabili".
- Le linee di credito non usate non sono considerate: il rischio puo' essere piu' basso.
