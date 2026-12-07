# Dati di test

Tutti i file qui sono **sintetici**: riproducono il formato documentato delle fonti
(SEC EDGAR companyfacts, FRED observations, BCE EXR csvdata, Tiingo daily prices) ma
i valori e le entita' sono inventati (es. "Example Corp", CIK 0000000001, ticker EXMPL)
proprio per non confonderli con dati reali. Non vanno mai usati come dati di mercato.

Quando la piattaforma girera' sul computer personale, il job notturno di controllo
del formato confrontera' le risposte reali con questi esempi.
- `french_5f_example.csv`, `french_mom_example.csv`: estratti sintetici nel formato dei CSV della
  Kenneth R. French Data Library (intestazione testuale, sezione mensile, sezione annuale).
