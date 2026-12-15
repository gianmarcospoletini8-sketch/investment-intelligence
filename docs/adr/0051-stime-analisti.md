# ADR 0051 — Stime degli analisti da Yahoo come "stima di terzi"

Stato: accettata (lista delle cose gratuite, "stime degli analisti da yfinance", dicembre 2026)

## Contesto

Il consenso degli analisti (utile per azione e ricavi attesi, prezzo obiettivo) e' utile per
capire che cosa il mercato si aspetta, ma le fonti ufficiali sono a pagamento. Yahoo lo
pubblica gratis tramite yfinance: dati non ufficiali, senza storico e senza garanzie.

## Decisione

- Adapter `dal/adapters/yahoo_estimates.py`: legge il "trend" degli utili (trimestre in
  corso, trimestre successivo, esercizio in corso e successivo) e i prezzi obiettivo.
- Ogni valore e' un fatto con natura **stima** (`Nature.ESTIMATE`), soggetto `EST:<id>`
  separato da quello dei bilanci, fonte `yfinance`, `known_at` = momento del download.
- Il periodo ha la fine data da Yahoo; l'inizio e' dedotto (fine meno 3 o 12 mesi).
  Durate diverse, date non valide, valute sconosciute, minimo > massimo e prezzi obiettivo
  non positivi vanno in quarantena.
- Il prezzo obiettivo e' un valore istantaneo alla data del download, nella valuta di
  quotazione del titolo.
- Il job notturno `estimates_yahoo` salva solo i valori cambiati rispetto all'ultima
  versione: lo storico delle revisioni nasce da qui in avanti.
- Le stime **non entrano in nessun calcolo** (DCF, screener, schede): sono mostrate nella
  scheda del titolo con l'etichetta "stima di terzi, non verificata". API:
  `GET /api/v1/instruments/{id}/estimates?as_of=`.

## Conseguenze

- Nessun costo e nessuna chiave. Se Yahoo cambia formato il job fallisce e il controllo di
  salute lo segnala; il resto della piattaforma non ne risente.
- Usare il consenso nei modelli (per esempio come scenario alternativo) richiede una
  decisione futura e qualche mese di storico delle revisioni.
