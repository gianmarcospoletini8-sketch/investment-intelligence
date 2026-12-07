# ADR 0015: statistiche con intervalli di confidenza, fattori Fama-French, punteggi

- Stato: accettata (7 dicembre 2026), Fase 3.3

## Contesto
Con 3-5 anni di dati giornalieri molte differenze di rendimento o di Sharpe tra titoli non
sono distinguibili dal caso. Un numero secco le fa sembrare certe. Per distinguere il
rendimento dovuto all'esposizione a fattori noti (mercato, dimensione, valore, ...) da
quello specifico serve una fonte gratuita e riconosciuta dei fattori.

## Decisione
- `iip.engines.quant.stats`: rendimento annuo geometrico, volatilita' dei log-rendimenti,
  Sharpe e Sortino sul tasso a breve, massimo calo con date, asimmetria, curtosi,
  Jarque-Bera. Ogni misura con intervallo al 95% da **bootstrap stazionario** (Politis e
  Romano 1994; blocco medio n^(1/3), 2.000 campioni, seme fisso). Sharpe anche con
  l'errore standard di **Lo (2002)** e annualizzazione corretta per l'autocorrelazione
  (ritardi fino a 10). Sotto 60 rendimenti nessuna statistica.
- Tasso privo di rischio a breve: Treasury bill 3 mesi (FRED DTB3, tasso di sconto
  convertito in rendimento effettivo) per USD; curva BCE AAA 3 mesi per EUR. Scaricati
  sempre dai job notturni anche se non sono nella watchlist. Se manca: zero, dichiarato.
- Nuova fonte **Kenneth R. French Data Library** (adapter `french`, job `factors_french`):
  5 fattori + momentum, USA ed Europa (questi in USD). `known_at` stimato = fine mese +
  60 giorni; i mesi piu' recenti restano fuori finche' quella data non e' passata.
- `iip.engines.quant.factors`: regressioni CAPM, FF3, FF5 + momentum su rendimenti mensili
  in eccesso (mesi completi, in USD), errori standard di **Newey-West** con ritardi
  floor(4 (T/100)^(2/9)); minimo 24 mesi, avviso sotto 36.
- Punteggi trasversali: valore (utile TTM / capitalizzazione), qualita' (ROIC), momentum
  12-1, bassa volatilita', crescita dei ricavi; valori estremi tagliati all'1% e 99%
  (valori osservati), z-score nel settore (campo `sector` della watchlist) se ha almeno 5
  titoli, altrimenti sull'intero universo; composito pesato 25/25/20/15/15, assente se
  manca oltre meta' del peso. Lo screener (3.5) li usera' su universi piu' ampi.
- Comandi `iip statistiche`, `iip fattori`; endpoint `/statistics` e `/factor-scores`;
  sezione "Rischio e rendimento" nella pagina del titolo.

## Conseguenze
Nuova dipendenza SciPy (distribuzione t per i p-value). Campi opzionali `sector` e
`factor_region` nella watchlist. Le regressioni dipendono dai dati di French: le revisioni
della libreria sono conservate come nuove versioni.
