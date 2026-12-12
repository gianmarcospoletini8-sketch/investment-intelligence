# ADR 0035 — Notizie per titolo e loro peso sul prezzo

Stato: accettata (passo N.1: fonti e archivio), Fase notizie

## Contesto

Il 12 dicembre 2026 l'utente ha chiesto di integrare le notizie di ogni titolo e di pesare
quanto influenzano il prezzo. Vincoli del progetto: solo fonti gratuite, spesa totale entro
15 euro al mese (AI al massimo 16 $), Python calcola e Claude interpreta, nessun dato
inventato, niente look-ahead. Piano approvato in quattro passi: N.1 fonti e archivio, N.2
misura dell'impatto (studio degli eventi), N.3 classificazione AI dei titoli nuovi, N.4
pagine e avvisi.

## Decisione (N.1)

- **Fonti**, ognuna indipendente (un errore non ferma le altre):
  - **SEC EDGAR 8-K e 6-K** (`sec_filings`, ufficiale, gratuita): comunicati degli
    emittenti USA e degli europei che depositano alla SEC (SAP, ASML, ENI, TotalEnergies).
    Gli item dell'8-K (es. 2.02 risultati, 5.02 dirigenti) sono la classificazione
    ufficiale dell'evento: danno l'argomento senza AI e coprono lo storico dal 2004.
  - **Finnhub** (`finnhub`, piano gratuito, uso personale): notizie dei titoli USA, circa
    un anno di storico, 60 richieste al minuto. Chiave `IIP_FINNHUB_API_KEY`, mandata
    nell'intestazione e mai nell'indirizzo. Una finestra con 200 o piu' articoli si divide
    a meta' (la fonte tronca le risposte grandi); se nemmeno un giorno basta, lo si dichiara.
  - **Yahoo** (`yahoo_news`, non ufficiale, via yfinance): ultime notizie anche dei titoli
    europei, nessuno storico; salvandole ogni notte l'archivio cresce da oggi.
  - Scartate: Tiingo (il piano gratuito non ha notizie, il Power a 30 $ solo 3 mesi),
    EODHD (ogni richiesta di notizie costa 5 delle 20 chiamate giornaliere che servono ai
    prezzi europei), Alpha Vantage (25 richieste al giorno).
- **Archivio**: tabella `news_item` (migrazione 0011), solo aggiunta, una riga per titolo,
  fonte e identificativo della notizia nella fonte. `known_at` = ora di pubblicazione. Si
  salvano titolo, sintesi, indirizzo, testata e categorie della fonte cosi' come sono;
  argomento, tono e peso si calcolano dopo e non sono dati di fonte.
- **Orario dei comunicati SEC**: `acceptanceDateTime` porta la 'Z' ma e' l'ora di New York
  (comportamento noto di EDGAR); si legge cosi'. Senza orario: inizio del giorno di
  deposito, segnato come stimato.
- **Doppioni** (`engines/news/dedup.py`): la stessa storia ripresa da piu' fonti o testate
  si raggruppa in lettura (stesso indirizzo, oppure entro 36 ore e titoli con almeno il 60%
  di parole significative in comune). La storia prende l'ora della prima uscita. I
  comunicati ufficiali restano eventi distinti. Il raggruppamento non si salva: si puo'
  migliorare senza riscaricare.
- **Seduta di reazione** (`engines/news/sessions.py`): prima dell'apertura o in un giorno
  senza seduta la reazione e' nella seduta seguente; a borsa aperta nella seduta stessa;
  dopo la chiusura nella successiva. Orari regolari per valuta (USD New York 9:30-16:00,
  EUR 9:00-17:30 ora di Francoforte); le sedute sono le date con un prezzo salvato.
- **Quali titoli**: quelli con un emittente (`subject`) e non solo di riferimento, compresi
  gli aggiunti dall'elenco generale (ADR 0034). Gli ETF sono esclusi.
- **Quando**: job notturno `news` (prima delle schede decisionali), `IIP_NEWS_ENABLED`
  per spegnerlo; comando `iip notizie [TITOLO ...] [--storico] [--anni N]` per scaricare
  subito e, con `--storico`, i comunicati SEC degli ultimi N anni (20). La prima volta
  Finnhub scarica un anno (circa 12 richieste per titolo), poi solo gli ultimi giorni.
- **API**: `GET /api/v1/instruments/{id}/news?days=90&as_of=...` (storie, argomento,
  seduta di reazione, versioni delle altre fonti, limiti) e `GET /api/v1/news/status`.

## Conseguenze

- Costo zero: le tre fonti sono gratuite. L'AI entra solo al passo N.3, sulle notizie
  nuove (Haiku in blocco, stima 0,5-2 $ al mese).
- Lo storico lungo e verificabile e' quello dei comunicati SEC: la misura storica del peso
  delle notizie (N.2) si fara' prima su quelli. Le notizie delle testate hanno un anno di
  storico (solo USA) e per l'Europa partono da oggi: e' un limite dichiarato nella vista.
- Sulle notizie del passato l'AI non dira' se erano positive o negative: il modello conosce
  come e' andata a finire (look-ahead). Il tono si misurera' dal prezzo, in Python.
- Le notizie non entrano nei segnali di acquisto finche' la taratura non mostra che servono.
