# ADR 0126 — Calcolatore BTP e titoli di Stato

Data: 2026-12-17 · Stato: accettata

## Contesto
La checklist (area E) chiede un calcolatore per i titoli di Stato: quanto rende davvero un BTP
comprato oggi, al netto delle imposte italiane, e quanto rischia se i tassi cambiano. Non
abbiamo prezzi gratuiti dei singoli BTP (Borsa Italiana MOT non ha un'interfaccia libera), per
cui i dati del titolo li inserisce l'utente.

## Decisione
- Motore puro `engines/bonds.py` (modello 1.0): date cedola a ritroso dalla scadenza, rateo
  in giorni effettivi sul periodo cedolare, prezzo tel quel, rendimento a scadenza con
  convenzione di mercato (capitalizzazione alla frequenza cedolare, risolto con Brent),
  rendimento netto con imposta sulle cedole e sullo scarto positivo (12,5% per i titoli di
  Stato), meno bollo 0,2%; duration di Macaulay e modificata, convessita', prezzo con tassi
  +/-100 pb; perdita a scadenza se comprato sopra 100 (va nello zainetto).
- Confronto con un conto deposito (26% e bollo 0,2%) se l'utente indica il tasso lordo.
- Confronto con la curva BCE AAA dell'ultimo giorno disponibile (non piu' vecchia di 10
  giorni), interpolata linearmente alla durata residua e convertita da capitalizzazione
  continua ad annua effettiva: la differenza e' uno spread stimato, non quello ufficiale.
  Il job notturno scarica ora anche le scadenze 1, 2, 5, 10 e 30 anni.
- `GET /api/v1/bond-calc`, pagina `/btp`.

## Conseguenze
- Nessun dato inventato: senza curva recente il confronto e' assente e lo si dice.
- Non tratta inflazione (BTP Italia/€i), titoli zero coupon a sconto con imposta sul
  disaggio di emissione, ne' commissioni.
