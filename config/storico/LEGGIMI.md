# Universo storico per la taratura (ADR 0032)

- `sp500_membri.csv`: periodi in cui ogni ticker e' stato nell'S&P 500, dal 2 gennaio 1996
  al 18 agosto 2026 (`end_date` vuota = ancora nell'indice). Copiato da
  `sp500_ticker_start_end.csv` del progetto https://github.com/fja05680/sp500
  (Copyright (c) 2019-2020 Farrell J. Aultman, licenza MIT). Il progetto ricostruisce la
  storia da Wikipedia e dai dati del libro "Trading Evolved" di A. Clenow; i primi anni
  (1996-2000) possono avere qualche titolo mancante. Per aggiornarlo basta sostituire il
  file con la versione nuova dello stesso progetto.
- `etf.json`: ETF USA con storia lunga usati come candidati del modello ETF. Si possono
  aggiungere o togliere voci; il comando `iip universo-storico` scarica i nuovi.

Testo della licenza MIT del file `sp500_membri.csv`:

Permission is hereby granted, free of charge, to any person obtaining a copy of this
software and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy, modify, merge,
publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.
