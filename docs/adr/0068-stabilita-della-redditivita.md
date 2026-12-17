# ADR 0068 — Stabilita' della redditivita'

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0007 (bilanci normalizzati), ADR 0025 (scheda di decisione)

## Contesto

La checklist (N4) chiede di misurare quanto oscillano negli anni il ROIC e i margini: una
redditivita' alta ma irregolare vale meno di una un po' piu' bassa e costante.

## Decisione

- Funzioni pure in `engines/fundamentals/stability.py` (modello 1.0) sugli indici annuali
  gia' calcolati: ROIC, margine operativo, margine lordo, margine del flusso di cassa libero.
- Ultimi 10 esercizi al massimo, almeno 5. Per ogni indice: mediana, minimo, massimo,
  scarto tipo, anni negativi, tendenza annua (minimi quadrati).
- Giudizio: stabile con scarto tipo fino a 3 punti o fino al 25% del livello medio;
  variabile fino al 50%; oltre, o con anni negativi, instabile. Il giudizio complessivo e'
  quello del ROIC, o del margine operativo se il ROIC ha troppi pochi anni.
- Restituito nella risposta di `GET /instruments/{id}/fundamentals` (chiave `stabilita`) e
  mostrato sotto la tabella degli indici.
- La scheda di decisione non cambia, per non rigenerare i commenti AI.

## Conseguenze

- Le soglie sono regole scritte, non stime: si possono cambiare con una nuova versione.
- Le societa' con pochi bilanci XBRL (europee prima dell'ESEF) restano "pochi anni".
