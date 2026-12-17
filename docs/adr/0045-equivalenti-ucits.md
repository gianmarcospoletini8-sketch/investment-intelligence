# ADR 0045 — Equivalenti europei degli ETF americani

Stato: accettata (checklist N2 "Equivalente UCITS", 12 dicembre 2026)

## Contesto

Taratura e strategie usano ETF americani (SPY, QQQ, EEM, IWM, IEF, GLD) perche' hanno la
storia piu' lunga e gratuita. Da un conto italiano non si possono comprare: manca il KID
richiesto dal regolamento europeo PRIIPs. Serve sapere cosa comprare davvero e quanto il
risultato dei test puo' differire con il fondo europeo.

## Decisione

- `config/ucits.json`: per ogni ETF americano un equivalente acquistabile in Italia, scelto
  sullo **stesso indice**, a accumulazione dove possibile, con ISIN, TER, replica, data di
  nascita, codici su Borsa Italiana e Xetra, categoria fiscale e fonte (justETF, verificati
  il 2026-12-14): SXR8 (S&P 500), SXRV (Nasdaq 100), XMME (MSCI EM), ZPRR (Russell 2000),
  SXRM/CBU0 (Treasury 7-10 anni, prezzi dalla quotazione di Londra in USD), PPFB (oro,
  ETC: redditi diversi). VWRL, IWDA ed EXSA sono gia' europei.
- I sei equivalenti entrano nella watchlist come riferimento (prezzi Yahoo ogni notte).
- `engines/etf/equivalents.py`: rendimenti mensili totali in euro sui mesi comuni ->
  rendimento annuo dei due, differenza annua, scarto di inseguimento, correlazione,
  differenza anno per anno. Almeno 12 mesi in comune.
- Pagina "ETF europei" e API `GET /api/v1/ucits`.

## Conseguenze

- La differenza include TER, ritenute sui dividendi dentro il fondo (15% sui dividendi USA
  per un fondo irlandese) e orari di chiusura diversi; l'oro non ha dividendi. I prezzi di
  Yahoo per le quotazioni europee partono di solito da qualche anno dopo la nascita del
  fondo: il confronto copre solo i mesi disponibili.
- I dati dei fondi vanno ricontrollati prima di comprare (TER e quotazioni cambiano).
