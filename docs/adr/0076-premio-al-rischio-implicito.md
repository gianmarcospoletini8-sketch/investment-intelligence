# ADR 0076 — Premio al rischio implicito

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0041 (regimi di mercato, CAPE di Shiller), ADR 0075 (salute del mercato)

## Contesto

La checklist (N5) chiede il rendimento atteso dall'S&P 500 ai prezzi di oggi meno il tasso
decennale, aggiornato ogni giorno, con dati gratuiti.

## Decisione

- Rendimento atteso reale = 1 / CAPE (utili reali medi di 10 anni, Shiller). Il CAPE e'
  mensile e usa il prezzo medio del mese: per oggi lo si porta avanti con SPY,
  CAPE_oggi = CAPE_mese x prezzo di oggi / prezzo medio di SPY nel mese.
- Premio = rendimento atteso reale - Treasury 10 anni reale (TIPS, FRED DFII10): e'
  l'"excess CAPE yield" di Shiller, reale contro reale. Accanto la versione nominale contro
  DGS10. DFII10 e DGS10 entrano fra le serie FRED sempre scaricate.
- Storia mensile dal 2003 (inizio dei TIPS): percentile di oggi e media; basso sotto il
  primo quartile, alto sopra il terzo. Solo valori noti alla data richiesta.
- Motore `engines/regime/risk_premium.py` (modello 1.0), API `GET /risk-premium`, scheda
  nella pagina Regimi. Calcolo leggero, fatto a ogni richiesta.

## Conseguenze

- E' una stima di lungo periodo: dice poco sui prossimi mesi, e lo si scrive nella pagina.
- Il CAPE di Shiller arriva con qualche settimana di ritardo: il prezzo di SPY lo tiene
  aggiornato, gli utili no.
