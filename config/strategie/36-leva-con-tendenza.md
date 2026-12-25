---
id: leva-con-tendenza
titolo: Leva 2x solo quando il mercato e' in tendenza (Gayed e Bilello)
famiglia: tendenza e allocazione
esito: misto
prova: strategia_leva_con_tendenza
origine: 2016
autori: Michael Gayed e Charlie Bilello ("Leverage for the Long Run", 2016)
---
## In breve

Si investe in un ETF che fa **il doppio dell'S&P 500 ogni giorno** quando l'indice e' **sopra la sua media degli ultimi 200 giorni di Borsa**, e si passa a titoli di Stato a breve quando va sotto. L'idea: la leva fa danni soprattutto nelle discese lunghe e nei mercati molto agitati, che arrivano quasi sempre quando l'indice e' sotto la media. E' uno dei pochi modi documentati per puntare a **rendere piu' dell'S&P 500**, ma con **piu' rischio**.

## Le regole

1. Si guarda l'S&P 500 (con i dividendi) e la media dei suoi ultimi 200 prezzi di chiusura.
2. Sopra la media: tutto nell'ETF S&P 500 a leva 2x giornaliera.
3. Sotto la media: tutto in titoli di Stato a breve (quasi liquidita').

## Da dove viene

Gayed e Bilello hanno pubblicato lo studio nel 2016, con i prezzi giornalieri dell'S&P 500 dal 1928 al 2015. Hanno provato leva 1,25x, 2x e 3x, con un costo della leva stimato all'1% l'anno e il controllo ogni giorno (in media circa cinque cambi l'anno). Con leva 2x e media a 200 giorni lo Sharpe (rendimento per unita' di rischio) e' stato **0,51 contro 0,30** del comprare e tenere l'indice, e nei quattro peggiori mercati in discesa le perdite massime sono state minori di quelle dell'indice senza leva.

Il limite: i loro conti **non contano le commissioni dei cambi** ne' le imposte, e la leva e' simulata, non quella di un ETF vero.

## Quando non funziona

- **Crolli improvvisi.** Fra il 19 febbraio e il 23 marzo 2020 l'S&P 500 ha perso circa il 34%: un ETF a leva 2x perde circa il doppio prima che il segnale scatti. Qui il controllo e' a fine mese, quindi un crollo dentro il mese si prende per intero.
- **Mercati che vanno su e giu' senza direzione.** Un ETF a leva giornaliera perde valore anche se l'indice torna al punto di partenza, e la media fa entrare e uscire spesso (falsi segnali).
- **Imposte italiane.** Ogni uscita in guadagno paga il 26% subito, e i guadagni degli ETF non si compensano con le perdite.
- **Testa.** Bisogna restare fermi con perdite che possono superare il 50%. Chi vende nel panico ottiene il peggio dei due mondi.

## Nella piattaforma

Strategia **Leva 2x con tendenza** della Taratura: SSO (ETF americano S&P 500 a leva 2x, dal 2006) se a fine mese SPY e' sopra la media dei suoi 200 giorni, altrimenti SHY (titoli di Stato USA 1-3 anni). I prezzi veri di SSO contengono gia' le spese e la perdita del ribilanciamento giornaliero della leva. Il controllo e' a fine mese, come tutte le scelte della Taratura, e non ogni giorno come nella ricerca: e' l'unico adattamento, scritto prima di vedere i risultati.

E' **solo una prova**: non entra nel satellite della modalita' Nucleo + satellite finche' non decidi tu di accettare il rischio della leva. L'equivalente europeo acquistabile e' lo Xtrackers S&P 500 2x Leveraged Daily Swap UCITS ETF (ISIN LU0411078552, costo 0,60% l'anno, su Borsa Italiana come XS2L), che la banca puo' considerare un prodotto complesso.
