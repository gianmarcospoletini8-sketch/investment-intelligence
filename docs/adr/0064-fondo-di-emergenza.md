# ADR 0064 — Fondo di emergenza

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0040 (PAC e obiettivi)

## Contesto

La checklist (N3) chiede quanti mesi di spese tenere fuori dal mercato prima di investire
il resto.

## Decisione

- Funzione pura `engines/goals/emergency.plan` (modello 1.0), regola pratica dichiarata:
  - si parte da 3 mesi di spese;
  - +3 mesi per un contratto a termine o per il lavoro autonomo;
  - +1 per un solo reddito in famiglia;
  - +1 per ogni persona a carico, fino a 3;
  - +1 per la casa di proprieta', oppure per l'auto se non c'e' la casa;
  - una correzione personale da -3 a +6;
  - il totale va da 1 a 12 mesi.
- Risultato: importo del fondo, quanto manca, mesi per completarlo al risparmio indicato e
  liquidita' gia' investibile. Accanto, il tasso BCE AAA a 3 mesi di oggi come riferimento
  per la liquidita' senza rischio (interessi prima delle imposte).
- API `POST /goals/emergency`, scheda nella pagina "PAC e obiettivi". I dati personali
  restano nel browser (localStorage), non nel database.

## Conseguenze

- E' una regola semplice e trasparente, non un calcolo di probabilita': ogni mese in piu'
  ha il suo motivo scritto, e l'utente puo' correggere.
