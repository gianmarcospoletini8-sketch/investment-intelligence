# ADR 0096 — Ricerca rapida per nome, ticker o ISIN

Stato: accettata (2026-12-17)

## Contesto
La checklist (N8, uso quotidiano) chiede di trovare un titolo per nome, ticker o ISIN da
qualunque pagina. Oggi l'unico modo e' scorrere l'elenco generale nella pagina Titoli.

## Decisione
- Motore puro `engines/search.py`: confronta il testo (minuscole, senza accenti) con ticker,
  ISIN, simboli delle fonti (es. ENI.MI) e nome. Punteggio: 0 ticker o ISIN identico,
  1 ticker che inizia con il testo, 2 simbolo di una fonte identico, 3 nome che inizia con il
  testo, 4 una parola del nome inizia con il testo, 5 testo nel nome, 6 testo nel ticker
  (5 e 6 solo da 2 caratteri). A pari punteggio: watchlist, poi con prezzi, poi alfabetico.
- Si cerca solo tra gli strumenti gia' noti (watchlist + universo storico, gli stessi
  dell'elenco generale): nessuna chiamata esterna, nessun dato inventato. L'elenco generale
  ora espone anche `isin` e `simboli`.
- API `GET /api/v1/search?q=&limite=` (massimo 50, predefinito 20).
- Casella di ricerca nell'intestazione di ogni pagina; il tasto "/" la attiva, frecce e Invio
  aprono la pagina dello strumento.

## Conseguenze
- Un titolo che la piattaforma non conosce non si trova: va prima aggiunto alla watchlist.
- Gli ISIN ci sono solo per gli strumenti della watchlist che li hanno nel file.
