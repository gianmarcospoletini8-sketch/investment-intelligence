# ADR 0066 — Flusso di cassa al netto delle stock option

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0007 (bilanci normalizzati), ADR 0017 (screener)

## Contesto

La checklist (N4) chiede di togliere dal flusso di cassa libero il costo delle azioni date
ai dipendenti. Nel rendiconto finanziario quel costo e' sommato al flusso operativo perche'
non esce denaro, ma paga davvero i dipendenti e diluisce i soci: nelle societa'
tecnologiche gonfia il flusso di cassa libero anche del 20-30%.

## Decisione

- Nuova voce dichiarata `share_based_compensation`, letta dai depositi XBRL
  (us-gaap:ShareBasedCompensation, poi AllocatedShareBasedCompensationExpense;
  ifrs-full:AdjustmentsForSharebasedPayments per le europee).
- Voce derivata `fcf_after_sbc` = flusso di cassa libero - stock option, calcolata solo se
  entrambe le voci esistono (mai stimata).
- Nuovi indici annuali `fcf_after_sbc_margin` e `sbc_to_revenue`, mostrati nella tabella
  degli indici della pagina del titolo.
- Nuovo campo dello screener `rendimento_fcf_netto_sbc` accanto a `rendimento_fcf`.
- La scheda di decisione non cambia: aggiungere un dato cambierebbe l'impronta delle prove
  e farebbe rigenerare tutti i commenti AI (costo).

## Conseguenze

- Il DCF parte dall'EBIT, dove le stock option sono gia' un costo: il suo valore non cambia.
- Le societa' che non riportano la voce restano senza indice: lo screener lo dice nel campo.
