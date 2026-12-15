# ADR 0049 — PAC con regole

Stato: accettata (checklist N2 "PAC con regole", 12 dicembre 2026)

## Contesto

Molti consigliano di versare di piu' dopo i cali e meno dopo i rialzi. Va verificato sullo
storico contro il PAC fisso, alla pari: stessi soldi messi da parte ogni mese.

## Decisione

- `PacSpec.rule = "cali"` (modello PAC 1.1): ogni mese si mette da parte la rata; si
  investe la rata per un moltiplicatore che dipende dal calo dal massimo dei 12 mesi prima
  (solo prezzi gia' visti): -20% o peggio 2x, -10% 1,5x, entro -3% dal massimo 0,5x,
  altrimenti 1x. Mai piu' di quanto messo da parte; il resto resta in liquidita' (senza
  interessi, ipotesi prudente) e conta nel valore finale. Imposta del 26% solo sul guadagno
  della parte investita.
- La pagina PAC e obiettivi mostra il PAC con regole accanto a quello fisso e trimestrale
  (valore finale netto, rendimento annuo del denaro, acquisti maggiorati e ridotti, soldi
  rimasti da parte).

## Conseguenze

- In un mercato che sale a lungo la regola lascia soldi fermi e di solito rende meno; nei
  periodi con crolli puo' rendere di piu'. Le soglie sono fisse e non tarate sullo storico,
  per non adattarle al passato.
