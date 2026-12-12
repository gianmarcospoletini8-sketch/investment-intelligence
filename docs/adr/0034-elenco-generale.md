# ADR 0034 — Elenco generale di titoli, ETF e indici, con aggiunta alla watchlist

Stato: accettata, Fase 5

## Contesto

Dopo l'universo storico (ADR 0032) il database contiene circa 300 titoli dell'S&P 500 e
113 ETF USA che la pagina iniziale non mostrava, se non come riepilogo della taratura. Il
12 dicembre 2026 l'utente ha chiesto di vederli comunque, in un elenco generale di
titoli, indici ed ETF, con un'icona cliccabile per portarli nella watchlist.

## Decisione

- **Elenco generale** (`GET /api/v1/general-list`, sezione "Titoli, indici ed ETF
  generali" nella pagina iniziale): la watchlist e i titoli ed ETF dell'universo storico,
  con tipo (titolo, indice, ETF), gruppo (settore, categoria o "S&P 500 (universo
  storico)"), ultimo giorno di prezzi salvato e stato. Ricerca per simbolo o nome, filtro
  per tipo, per gruppo e per presenza nella watchlist.
- **Indici**: la piattaforma segue gli indici tramite il loro ETF. Oltre agli indici di
  riferimento della watchlist (beta e confronti), sono "indici" gli ETF dell'universo
  storico delle categorie "Azioni USA" e "Mondo" (es. VTI, DIA, MDY, ACWI); gli altri sono
  ETF.
- **Aggiunta con la stella**: `POST /api/v1/watchlist/aggiunti` scrive l'aggiunta in
  `config/watchlist_aggiunti.json`, fuori da git (cosi' `git pull` in `aggiorna.bat` non
  lo tocca mai). `load_watchlist` unisce questo file alla watchlist principale per tutti
  (API, comandi, aggiornamenti notturni): chi c'e' gia' resta com'e', e il CIK di un
  titolo SEC aggiunto entra tra quelli di cui si scaricano i bilanci. Togliere
  (`DELETE /api/v1/watchlist/aggiunti/{id}`) vale solo per gli aggiunti; i dati gia'
  scaricati restano nel database.
- **Fonti dei titoli aggiunti**: solo Yahoo per i prezzi notturni, perche' Tiingo
  gratuito ha un tetto di simboli al mese gia' usato dall'universo storico. Gli ETF
  aggiunti sono "riferimento" (prezzi e confronti, non valutati), come quelli della
  watchlist.
- **Non aggiungibili**: i titoli non piu' quotati (nessun prezzo nuovo da scaricare).
- Il servizio `api` monta `config/` in scrittura (il `worker` resta in sola lettura).

- **Pagina di ogni strumento** (aggiunta il 12 dicembre 2026, PR 56): il simbolo e'
  cliccabile per tutti quelli con prezzi salvati, anche fuori dalla watchlist. Le letture
  e i calcoli su richiesta di un solo titolo (prezzi, notizie, serie, tecnica,
  statistiche, bilanci, valutazione, multipli) usano la watchlist allargata a tutto
  l'universo storico (`browse_watchlist`); i lavori su tutta la watchlist (decisioni,
  screener, taratura, notti) no. `GET /api/v1/instruments/{id}/info` dice nome, tipo e
  se e' nella watchlist; la pagina avvisa quando non lo e' e offre la stella.
- **Nomi**: dall'elenco SEC corrente (`company_tickers_exchange.json`, una richiesta al
  giorno tenuta in memoria dall'API, solo se c'e' lo User-Agent SEC); per i titoli non
  piu' quotati il nome salvato dall'universo storico.

## Conseguenze

- Un titolo aggiunto entra da subito nelle decisioni, nello screener e nella taratura
  basata sulla watchlist: i risultati di quelle pagine cambiano con l'elenco scelto.
- Il settore di un titolo aggiunto e' vuoto (l'universo storico non lo conosce): nello
  screener non entra nei confronti per settore finche' non si aggiunge a mano in
  `config/watchlist.json`.
