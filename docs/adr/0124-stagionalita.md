# ADR 0124 — Stagionalità con test corretti per le prove multiple

Stato: accettata (2026-12-17)

## Contesto
La checklist (area E) chiede gli effetti di calendario (mesi migliori e peggiori, "sell in
May") con un test che dica se l'effetto e' reale o frutto del caso.

## Decisione
- Motore puro `engines/seasonality.py` sui livelli a rendimento totale di fine mese (solo
  mesi completi e consecutivi).
- Per ogni mese: media, mediana, quota di anni positivi, test di Welch contro gli altri
  undici mesi; i 12 valori p sono corretti con Holm-Bonferroni. Soglia 5%, almeno 5 anni.
- "Sell in May": maggio-ottobre contro novembre (anno prima)-aprile, test t appaiato sulle
  differenze anno per anno.
- API `GET /api/v1/instruments/{id}/seasonality?anni=`; riquadro "Stagionalità" nella pagina
  di ogni titolo, ETF o indice.

## Conseguenze
- Con lo storico attuale (spesso dal 2016) i test hanno poca potenza: il verdetto lo dice.
- Un mese molto diverso fa sembrare diversi anche gli altri nel confronto "contro tutti": il
  riquadro mostra media e p corretto di ogni mese per leggerlo con giudizio.
