# ADR 0075 — Salute del mercato

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0032 (universo storico), ADR 0041 (regimi di mercato)

## Contesto

La checklist (N5) chiede la "salute del mercato": quanti titoli dell'S&P 500 stanno sopra
la media di 200 giorni, quanti fanno nuovi massimi e minimi, quanto pesano i giganti.

## Decisione

- Universo: i titoli dell'universo storico (campione di circa 300 membri dell'S&P 500 piu'
  la watchlist), ciascuno contato solo nei giorni in cui era nell'indice secondo l'elenco
  storico dei membri: i titoli usciti o falliti restano nel passato (niente distorsione da
  sopravvivenza). Dopo l'ultima data dell'elenco si assume la composizione nota.
- Motore `engines/regime/breadth.py` (modello 1.0), prezzi rettificati per gli split:
  quota sopra la media di 200 giorni, nuovi massimi e minimi di 52 settimane (chiusura al
  massimo o minimo degli ultimi 252 giorni), almeno 30 titoli valutabili. Stato ampia
  (oltre 60%), media, stretta (sotto 40%); percentile rispetto agli ultimi 5 anni.
  Divergenza: SPY entro il 3% dal massimo di un anno con meno della meta' dei titoli
  sopra la media.
- Concentrazione: il peso dei primi 10 titoli richiederebbe la composizione dell'indice,
  non gratuita. Si usa la differenza di rendimento a 12 mesi fra S&P 500 classico (SPY) e
  a pesi uguali (RSP): oltre 5 punti = rialzo trainato da pochi giganti.
- Ogni sera il job `universe_prices` aggiorna da Yahoo (gratis, senza toccare il limite
  Tiingo) i titoli dell'universo ancora nell'indice e RSP; il job `breadth` calcola e salva
  un calc_run `salute_mercato`. Comando `iip salute-mercato`, API `GET /market-breadth`,
  scheda "Salute del mercato" nella pagina Regimi.

## Conseguenze

- Circa 200 richieste Yahoo in piu' la prima sera di ogni giorno di borsa (solo i giorni nuovi).
- E' un campione, non l'indice intero: la quota puo' differire di qualche punto da quella
  pubblicata dai fornitori di dati.
