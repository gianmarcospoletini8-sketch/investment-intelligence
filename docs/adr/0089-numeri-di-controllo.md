# ADR 0089 — Numeri di controllo

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0004 (bilanci e indici)

## Contesto

I test dei bilanci usano aziende fittizie con numeri tondi: dicono se il codice e'
coerente con se stesso, non se torna con i bilanci veri. La checklist (N7) chiede test
che confrontino i calcoli con valori noti presi dai bilanci ufficiali.

## Decisione

- `tests/unit/test_control_numbers.py` ricostruisce dal formato XBRL (stessi concetti
  us-gaap che la SEC pubblica) due esercizi reali e controlla i risultati contro quanto le
  societa' riportano nei 10-K:
  - Apple, esercizio chiuso il 30/9/2023: utile lordo 169.148, flusso di cassa libero
    99.584, EBITDA 125.820, FCF al netto delle stock option 88.751 (milioni di dollari);
    margine lordo 44,1%, operativo 29,8%, netto 25,3%, aliquota effettiva 14,7%.
  - Microsoft, esercizio chiuso il 30/6/2024: utile lordo 171.008, flusso libero 74.071;
    margine lordo 69,8%, operativo 44,6%, aliquota 18%.
  - Formule da manuale: crescita composta (da 100 a 200 in 10 anni = 7,177%) e modello di
    Gordon (dividendo 2, costo del capitale 10%, crescita 5% = 42).
- Sono test normali: girano a ogni modifica in locale e nella CI, senza rete.

## Conseguenze

- Un cambio alla mappatura dei concetti o alle formule che sposta questi numeri fa
  fallire la CI.
- Le date degli esercizi nei test sono semplificate al 31 dicembre: si controllano i
  valori, non il calendario fiscale.
