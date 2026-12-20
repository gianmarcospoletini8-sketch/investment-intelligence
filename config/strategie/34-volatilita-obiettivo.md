---
id: volatilita-obiettivo
titolo: Volatilita' obiettivo (gestire il rischio, non il rendimento)
famiglia: tendenza e allocazione
esito: pari_meno_rischio
prova: strategia_volatilita_obiettivo
origine: 2017
autori: Alan Moreira e Tyler Muir ("Volatility-Managed Portfolios", 2017)
---
## In breve

Si investe di meno quando il mercato e' agitato e di piu' quando e' calmo. Le fasi di alta volatilita' tendono a durare (la volatilita' di oggi prevede quella di domani), ma non portano rendimenti piu' alti: ridurre l'esposizione in quelle fasi riduce il rischio senza togliere molto rendimento.

## Le regole

1. A fine mese misura la volatilita' annua dell'indice sugli ultimi 21 giorni di Borsa.
2. Quota in azioni = volatilita' obiettivo / volatilita' misurata, al massimo 100% (senza leva).
3. Il resto in titoli di Stato a breve.

## Da dove viene

Moreira e Muir (Journal of Finance, 2017) mostrano che scalare l'esposizione al mercato (e a molti fattori) con l'inverso della varianza recente aumenta lo Sharpe e produce un rendimento in eccesso positivo rispetto al mercato. Molti fondi e indici "risk control" usano la stessa idea.

## Cosa dice la ricerca dopo

Cederburg, O'Doherty, Wang e Yan (Journal of Financial Economics, 2020) rifanno la prova su 103 strategie con regole realistiche, decise senza conoscere il futuro: il vantaggio non e' sistematico, e spesso sparisce. Senza leva, la versione per privati riduce il rischio ma anche il rendimento.

## Quando non funziona

Nei crolli improvvisi (febbraio-marzo 2020) la volatilita' sale dopo il primo calo: si esce tardi e si rientra tardi.

## Nella piattaforma

Nuova strategia **Volatilita' obiettivo** della Taratura: obiettivo fisso 15% l'anno (circa la volatilita' storica di lungo periodo dell'S&P 500, fissata a priori), SPY + SHY, controllo ogni fine mese, senza leva. Si giudica con la prova **pari con meno rischio**.
