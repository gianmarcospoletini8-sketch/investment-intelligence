# ADR 0033 — Strategie alternative ai segnali di acquisto

Stato: accettata, Fase 5 (2026-12-12)

## Contesto

La taratura sull'universo storico (ADR 0032; 10 anni, 2016-12 / 2026-11) mostra che nessuna
combinazione segnale di acquisto + regola di vendita batte l'S&P 500 (+14,1% l'anno in euro):
le migliori (DCF con vendita sopra il Bull o a -25%) fanno circa +13%, sopra l'FTSE All-World
(+11,4%). Il segnale "utili medi del ciclo", il migliore sulla sola watchlist, crolla con un
universo largo. Causa principale: pochi titoli "a sconto" e molta liquidita'; l'indice e' stato
trainato da pochi titoli grandi in forte crescita. L'utente chiede una strategia diversa che
possa battere realisticamente l'S&P 500 o l'FTSE All-World.

## Decisione

Si aggiungono alla simulazione della taratura (solo con l'universo storico, per non scegliere i
titoli col senno di poi) sei strategie a pesi, con regole fissate prima di vedere i risultati
(`engines/decision/strategies.py`, versione 1.0):

1. momentum: a fine trimestre i 20 titoli dell'S&P 500 alla data con l'andamento 12-1 piu'
   alto, a pesi uguali;
2. qualita' + momentum: lo stesso fra i titoli con il punteggio di qualita' della scheda dalla
   mediana in su;
3. rotazione ETF: ogni mese i 3 ETF piu' forti (12-1) a pesi uguali; con 12 mesi negativi la
   quota va su IEF (momento assoluto);
4. nucleo + satellite: 70% SPY e 30% in ciascuna delle tre.

L'andamento si misura anche sui 12 mesi prima del periodo; finche' una strategia non puo'
scegliere, i soldi restano in SPY. Il simulatore (2.3) ribilancia con banda di 1 punto e
incassa all'ultimo prezzo un titolo che smette di essere quotato.

Criterio di promozione, deciso prima: batte l'S&P 500 in entrambe le meta' del periodo, a 10 e
a 16 anni. Non si sceglie la variante migliore sul totale.

## Conseguenze

- Nessuna migrazione: risultati nel calc_run `taratura` (chiave `simulazione.strategie`).
- La pagina Taratura mostra una sezione "Strategie alternative" con grafico, tabella, costi e
  la colonna "batte l'S&P 500 in entrambe le meta'".
- Con 10.000 euro le commissioni minime (2,50 euro) pesano sulle strategie con molti titoli:
  e' un limite reale, mostrato nella colonna costi.
- Limiti: un solo campione di 300 titoli; bilanci SEC dal 2009 (qualita' disponibile solo da
  allora); provare sei strategie aumenta la probabilita' di trovarne una vincente per caso.

## Aggiunta 1.1 (2026-12-12): multifattore

Su richiesta dell'utente, regole fissate prima dei risultati: a fine trimestre i 40 titoli
dell'S&P 500 alla data con la media piu' alta dei ranghi di qualita' (punteggio della
scheda), valore (rendimento degli utili 1/PE e del free cash flow, PE negativo = il meno
economico) e momentum 12-1, a pesi uguali; anche la versione 70% SPY + 30%. Stesso criterio
di promozione (entrambe le meta', 10 e 16 anni).
