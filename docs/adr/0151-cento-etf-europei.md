# ADR 0151: I 100 ETF europei

- Stato: accettata
- Data: 2026-12-25
- Collegate: ADR 0031 e 0032 (modello ETF e universo storico), 0034 (elenco generale), 0043
  (contatore delle prove), 0045 (equivalenti UCITS)

## Contesto

L'utente ha chiesto "i migliori 100 ETF" da mettere nella piattaforma. C'erano già 113 ETF
americani, utili per i test ma non comprabili dall'Italia, e una decina di europei. Il modello
ETF della Taratura sceglieva quindi quasi solo fondi che l'utente non può comprare.

## Decisione

- `config/etf_ucits.json`: 100 fondi UCITS (o ETC per oro e argento), con ISIN, indice, costo,
  dimensione, replica, dividendi, data di nascita, codici di Milano e Xetra, simbolo Yahoo,
  giorno e pagina di justETF da cui vengono i dati. I criteri sono nel file e nella pagina:
  un solo fondo per indice, almeno 400 milioni di euro, costo fino allo 0,75%, niente leva,
  varietà. Il rendimento passato **non** è un criterio.
- L'elenco non entra nella watchlist, che guida report, avvisi e confronti. I fondi stanno
  nell'elenco generale e nella ricerca, hanno la loro pagina, e la stella li aggiunge alla
  watchlist. Se un id è già nella watchlist vale la definizione della watchlist.
- Lavoro notturno `ucits_prices`: prezzi da Yahoo. Un simbolo che non risponde viene
  registrato con il suo errore e non ferma gli altri.
- Pagina "ETF europei": tabella con filtro e ordine, sopra agli equivalenti. API
  `GET /api/v1/ucits/elenco`.
- Taratura: scelta "ETF del modello" (americani o 100 europei; `iip taratura --etf-europei`,
  API `etf_europei`). Cambia solo il modello ETF. Le strategie della libreria e la rotazione
  ETF usano ancora l'elenco americano, così la promozione (ADR 0055) resta confrontabile.
  Le prove con l'elenco europeo si contano a parte (versione con suffisso `-ucits`).

## Conseguenze

- L'elenco è scelto oggi fra fondi sopravvissuti e cresciuti: la prova storica sugli ETF
  europei è un po' ottimistica (survivorship). La pagina Taratura lo scrive.
- Molti fondi hanno meno anni di prezzi dei corrispondenti americani: nei primi anni il modello
  sceglie fra meno candidati.
- I simboli Yahoo derivano dai codici di Xetra o Milano letti su justETF e si verificano alla
  prima notte di aggiornamento.
- Costi e dimensioni sono una fotografia: vanno riletti ogni tanto e prima di comprare.
