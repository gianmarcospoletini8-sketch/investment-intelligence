# ADR 0016: backtest con conoscenza dell'epoca, costi realistici e controllo delle prove

- Stato: accettata (7 dicembre 2026), Fase 3.4

## Contesto
Un backtest ingannevole e' peggio di nessun backtest. Gli errori tipici: usare dati non
ancora noti alla data (prezzi rettificati scaricati oggi, correzioni, eventi registrati
dopo), ignorare i titoli usciti dal listino, eseguire al prezzo del segnale, trascurare
costi e imposte, provare molte varianti e mostrare solo la migliore.

## Decisione
- Nuovo pacchetto `iip.engines.backtest` (puro). I motori possono importare anche
  `iip.dal.universe` (funzione pura `universe_as_of`).
- **Vista as-of imposta dal motore** (`data.MarketView`): a ogni data di ribilanciamento T
  la strategia riceve solo barre con data <= T e `known_at` <= decisione (inizio del
  giorno dopo T a New York), eventi societari, di quotazione e cambi noti allora. La
  strategia non riceve mai i dati completi. Le correzioni tardive restano invisibili fino
  a quando sono note (il loader passa tutte le versioni: `Repository.bar_versions`).
- **Universo di T** dagli eventi di quotazione noti (ADR 0005); un titolo senza eventi
  noti e' nell'universo se ha un prezzo noto negli ultimi 5 giorni feriali (dedotto,
  dichiarato nel rapporto di copertura). Campo `isin` nella watchlist per collegare gli
  eventi ESMA e per le imposte sulle transazioni.
- **Esecuzione** alla prima seduta dopo T, all'apertura (o alla chiusura se l'apertura
  manca o se richiesto); gli ordini sono dimensionati a T (quote fissate sul prezzo di T).
  Vendite prima degli acquisti, niente leva ne' vendite allo scoperto, acquisti ridotti
  se la liquidita' non basta, nessun ordine sotto l'1% del patrimonio.
- **Rendimenti realizzati** con la conoscenza finale dei dati (sono cio' che l'investitore
  avrebbe ottenuto); dividendi in liquidita' alla data di stacco; portafoglio in euro.
- **Costi**: commissione 0,10% con minimo 2,50 EUR; mezzo spread 5/15/40 punti base per
  liquidita' (controvalore medio a 20 sedute >= 25 mln / >= 2 mln / resto, noto a T);
  ordine limitato al 5% di quel controvalore; imposte sulle transazioni sugli acquisti di
  emittenti IT (0,10%, 0,20% dal 2026), FR (0,3%, 0,4% dal 1 aprile 2025), ES (0,2% dal
  16 gennaio 2021), sempre applicate perche' le soglie di capitalizzazione non sono
  verificabili; imposta del 26% su plusvalenze e dividendi facoltativa, con minusvalenze
  compensabili per 4 anni (regime amministrato).
- **Uscite dal listino**: liquidazione alla data dell'evento con rendimento di uscita
  -30% (ipotesi, Shumway 1997), sensitivita' a 0% e -100% quando ci sono uscite.
- **Fuori campione**: ultimo 20% delle sedute in cassaforte; sviluppo sul resto con
  walk-forward a finestra di stima crescente, prova di N mesi, embargo di un periodo di
  ribilanciamento. La cassaforte si apre solo con `--apri-cassaforte`, con la
  configurazione migliore sull'intero sviluppo; ogni apertura resta in `calc_run` e una
  riapertura dello stesso studio e periodo e' segnalata.
- **Prove multiple**: Sharpe deflazionato (Bailey e Lopez de Prado 2014) sul numero di
  prove dello studio, comprese quelle delle esecuzioni precedenti con lo stesso `nome`;
  probabilita' di sovradattamento con CSCV a 16 blocchi (Bailey e altri 2017).
- Strategie su soli prezzi: `pesi_uguali`, `compra_e_tieni` (anche per il benchmark),
  `momentum`, `bassa_volatilita`, `trend_sma` (dalla Fase 4.4 anche `inverso_volatilita`,
  `varianza_minima`, `parita_rischio`, ADR 0023). Specifica in JSON validata (campi e
  parametri sconosciuti o fuori intervallo bloccano), massimo 200 configurazioni.
- `iip backtest FILE [--apri-cassaforte]`, API `/api/v1/backtest`, pagina "Backtest".

## Conseguenze
Quote frazionarie (l'arrotondamento ad azioni intere non e' simulato), nessun costo di
cambio valuta, ritenute estere sui dividendi non modellate. Il walk-forward concatena i
rendimenti di prova senza il costo di cambiare configurazione. Con l'universo preso dalla
watchlist di oggi il survivorship bias resta: e' dichiarato a ogni esecuzione. Le
strategie sui fondamentali passeranno dallo screener (3.5).
