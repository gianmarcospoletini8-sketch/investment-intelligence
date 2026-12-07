# ADR 0017: screener con regole scritte, tre esiti e confidenza per riga

- Stato: accettata (7 dicembre 2026), Fase 3.5

## Contesto
Uno screener ingannevole scarta in silenzio i titoli con dati mancanti (premiando chi
pubblica meno), confonde unita' (2 = 2 euro o 2 miliardi? 10 = 10% o 0,10?), mescola
qualita' dell'azienda e convenienza del prezzo in un solo numero e usa dati non ancora
noti alla data dello screen.

## Decisione
- Nuovo pacchetto `iip.engines.screener` (puro): `spec` (campi, unita', filtri, regole
  dello screen) ed `evaluate` (esiti e punteggi). Il calcolo dei dati per titolo e'
  in `iip.analysis.screener`, che riusa i motori gia' esistenti (serie as-of, tecnica,
  indici di bilancio, capitalizzazione as-of, ultima valutazione salvata).
- **Regole in JSON** (`config/screener_esempio.json`): `filtri` con `campo`, `op`
  (`<`, `<=`, `>`, `>=`, `tra`), `valore` e `unita`. Per i campi in euro (`EUR`,
  `mln EUR`, `mld EUR`) e in percentuale (`%`, `frazione`) l'unita' e' obbligatoria:
  una regola ambigua viene rifiutata. Il catalogo dei campi e' in
  `GET /api/v1/screener/fields` e nella pagina.
- **Tre esiti** per titolo: *passa* (tutti i filtri valutabili e soddisfatti), *non
  passa* (almeno un filtro valutabile fallisce, con il valore), *non valutabile*
  (nessun filtro fallisce ma manca un dato, con il motivo, oppure confidenza sotto la
  `confidenza_minima`). I non valutabili sono elencati, mai scartati in silenzio.
- **Solo dati noti alla data** (`--as-of`): prezzi, bilanci, cambi e valutazioni sono
  letti con la vista as-of. Gli indicatori tecnici ancora in assestamento contano come
  dato mancante.
- **Confidenza per riga** (0-1) = minimo della qualita' dei dati usati dai filtri e dai
  punteggi con peso: qualita' della serie prezzi (ADR 0013); bilancio piu' vecchio di
  15 mesi o valutazione DCF piu' vecchia di 180 giorni -> 0,8.
- **Punteggi** qualita', convenienza del prezzo, momentum, bassa volatilita', crescita:
  z-score delle componenti nel settore (minimo 5 titoli, altrimenti intero universo,
  dichiarato) con `cross_sectional_scores` (ADR 0015), poi media. Qualita' e convenienza
  restano colonne separate; il composito (pesi dello screen, default 40/30/30
  qualita'/convenienza/momentum) e' calcolato solo se e' disponibile piu' della meta'
  del peso. Ordine dei risultati: composito decrescente (senza composito in fondo).
- Ogni screen e' salvato in `calc_run` (modello `screener`) con regole, dati e motivi;
  comando `iip screener FILE [--as-of]`, API `POST /api/v1/screener`, pagina "Screener".

## Conseguenze
- Lo screen e' riproducibile: stesse regole e stessa data danno lo stesso risultato.
- Con pochi titoli in watchlist i punteggi sono relativi a quei titoli; e' dichiarato.
- La convenienza rispetto al DCF richiede una valutazione gia' eseguita (`iip valuta`).
- Universo = watchlist; un universo piu' ampio (indici interi) resta per una fase
  successiva.
