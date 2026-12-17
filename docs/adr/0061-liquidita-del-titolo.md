# ADR 0061 — Liquidita' del titolo

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0016 (costi nel backtest), ADR 0028 (portafoglio simulato)

## Contesto

La checklist (N3) chiede i giorni necessari per vendere la posizione e lo spread medio,
utili sulle piccole europee. Le fonti gratuite non danno denaro e lettera storici.

## Decisione

- Funzioni pure in `engines/liquidity.py` (modello 1.0), sulle ultime 60 sedute della fonte
  di prezzo preferita, o di quella con piu' volumi se la preferita ne ha meno di 20:
  - controvalore scambiato al giorno = mediana di chiusura x volume, in euro col cambio BCE;
  - giorni per vendere = posizione / (10% del controvalore giornaliero);
  - spread stimato con Abdi e Ranaldo (2017) da massimo, minimo e chiusura di due sedute
    consecutive (almeno 20 coppie), dichiarato come stima;
  - livello: alta fino a 1 giorno, media fino a 5, bassa oltre; con spread stimato dell'1% o
    piu' una liquidita' "alta" scende a "media".
- Posizione considerata, in quest'ordine: importo scelto nella pagina; posizione nel
  portafoglio simulato; posizione massima per titolo (capitale simulato x 10%).
- API `GET /instruments/{id}/liquidity?importo_eur=`, scheda "Liquidita' del titolo" nella
  pagina di ogni strumento.

## Conseguenze

- Lo spread e' una stima statistica e puo' risultare zero sui titoli molto liquidi: e' un
  ordine di grandezza, non un prezzo.
- I volumi di Yahoo per le borse europee contano spesso solo la borsa principale: la
  liquidita' reale puo' essere piu' alta.
