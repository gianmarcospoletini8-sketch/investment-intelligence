# ADR 0032 — Universo storico gratuito per la taratura

Stato: accettata, Fase 5

## Contesto

La taratura (ADR 0031) rigiocava le regole sui titoli della watchlist di oggi: pochi
titoli (il segnale "ciclo" poggiava su 5) e scelti col senno di poi (sopravvissuti e
vincitori). L'11 dicembre 2026 l'utente, dopo l'analisi dei costi di una simulazione a 50
anni, ha scelto la strada gratuita: circa 300 titoli con i dati gratuiti e il resto del
limite mensile di Tiingo per indici ed ETF, con un'ampia scelta di ETF.

## Decisione

- **Chi era nell'indice e quando**: `config/storico/sp500_membri.csv`, periodi di ogni
  ticker nell'S&P 500 dal 1996 (progetto github.com/fja05680/sp500, licenza MIT, vedi
  `config/storico/LEGGIMI.md`). Si aggiorna sostituendo il file.
- **Campione di 300 titoli** tra tutti i ticker che sono stati nell'indice in qualunque
  momento dal 1° gennaio 2010, in ordine di impronta SHA-256 del ticker (seme fisso): la
  scelta non dipende dai rendimenti. A ogni fine mese entrano solo i titoli del campione
  che quel giorno erano nell'indice (tra 176 e 185, oltre alla watchlist).
- **Prezzi**: i titoli ancora quotati da Tiingo e Yahoo (confronto come per la
  watchlist); quelli non piu' quotati solo da Tiingo, l'unica fonte gratuita che li ha. Il
  comando conta i simboli Tiingo del mese e resta sotto 480 su 500, watchlist compresa;
  oltre, per i quotati usa solo Yahoo e rimanda gli altri al mese dopo. Un titolo e'
  usabile solo se i prezzi coprono i suoi periodi nell'indice (tolleranza 31 giorni): un
  ticker riusato da un'altra societa' non passa.
- **Bilanci**: SEC companyfacts (XBRL, dal 2009). Il CIK viene dall'elenco SEC corrente
  per i quotati e, per gli altri, dal nome Tiingo confrontato con l'elenco completo dei
  nomi SEC (`cik-lookup-data.txt`). Un titolo e' usabile solo se i bilanci coprono il
  periodo nell'indice.
- **ETF**: `config/storico/etf.json`, 113 ETF USA senza leva (mercati, stili, settori,
  paesi, obbligazioni, materie prime, valute), solo da Yahoo (nessun limite di simboli).
  Nella taratura con l'universo storico diventano candidati del modello ETF accanto ai 9
  di `CORE_ETFS`. Sono strumenti di analisi: dall'Italia si comprano gli UCITS
  corrispondenti.
- **Gli indici restano fuori** per ora: quelli gratuiti su Yahoo sono solo prezzo, senza
  dividendi, e falserebbero il confronto. Le serie lunghe con dividendi (French, MSCI)
  sono il passo successivo.
- Il piano risolto (stato di ogni titolo, simboli Tiingo usati nel mese) si salva in
  `calc_run` con modello `universo_storico`: nessuna migrazione.
- `iip universo-storico` scarica a rate e si puo' rilanciare; `iip taratura --storico`
  (o la casella nella pagina Taratura) usa l'universo per data, fino a 16 anni.
- Un titolo uscito dalla borsa prima dei 12 mesi vale fino all'ultimo prezzo (incasso
  dell'acquisizione o perdita del fallimento). Il portafoglio "a pesi uguali" usa solo i
  titoli presenti alla prima data.

## Conseguenze

- Restano esclusi i titoli del campione senza prezzi gratuiti, senza CIK trovato o senza
  bilanci XBRL: la taratura dichiara per ogni mese quanti erano nell'indice e quanti
  esclusi (`universo_storico.copertura`).
- Prima del 2010 non ci sono bilanci XBRL: l'universo storico arriva a 16 anni.
- Ogni rilancio mensile del comando usa di nuovo un simbolo Tiingo per titolo del
  campione: circa 300 piu' la watchlist, sotto il limite di 500.
