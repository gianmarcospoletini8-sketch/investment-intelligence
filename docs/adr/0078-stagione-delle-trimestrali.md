# ADR 0078 — Stagione delle trimestrali

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0075 (salute del mercato, stesso universo), ADR 0004 (fondamentali SEC)

## Contesto

La checklist (N5) chiede quante societa' hanno utili sopra l'anno prima e la crescita
aggregata, dai dati SEC. Scaricare ogni sera i bilanci completi delle circa 200 societa'
dell'universo storico costerebbe centinaia di MB al giorno.

## Decisione

- Nuova fonte ufficiale `sec_frames`: le "frames" XBRL della SEC danno in una richiesta il
  valore di una voce per tutte le societa' in un trimestre di calendario (la SEC assegna
  ogni trimestre fiscale al trimestre di calendario piu' vicino). Voci: utile netto
  (NetIncomeLoss), utile per azione diluito (o base), ricavi (Revenues, poi
  RevenueFromContractWithCustomerExcludingAssessedTax, poi SalesRevenueNet).
- Universo: le societa' dell'universo storico ancora nell'S&P 500 e quelle USA della
  watchlist.
- Motore `engines/fundamentals/earnings_season.py` (modello 1.0): per trimestre societa'
  che hanno depositato, quota con utile per azione (o utile) sopra lo stesso trimestre
  dell'anno prima, quota con ricavi in crescita, crescita aggregata di utili e ricavi
  (somme sulle societa' confrontabili). Stagione "in corso" fino a 45 giorni dalla
  chiusura del trimestre.
- Job `earnings_season`: la prima volta gli ultimi 8 trimestri, poi ogni sera gli ultimi 2
  (piu' l'anno prima): circa 16-24 richieste. Ogni calcolo e' un calc_run
  `stagione_trimestrali`; la vista prende l'ultima versione di ogni trimestre.
  Comando `iip trimestrali`, API `GET /earnings-season`, scheda nella pagina Regimi.

## Conseguenze

- Nessuna stima degli analisti (non gratuita): si misura la crescita, non la "sorpresa".
- Le frames contengono gli ultimi valori depositati (anche correzioni): la storia non e'
  "as of". Formato verificato solo su un esempio scritto a mano (data.sec.gov non
  raggiungibile dal contenitore di sviluppo).
