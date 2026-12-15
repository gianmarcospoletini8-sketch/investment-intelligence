# ADR 0037 — Report settimanale su Telegram

Stato: accettata, Fase 5.6 (prima voce delle "4 priorità" della checklist, 12 dicembre 2026)

## Contesto

Il progetto della Fase 5 (approvato il 9 dicembre 2026) prevede un report ogni sabato
mattina: cosa e' cambiato nella settimana, avvisi, portafoglio simulato contro il
benchmark, decisioni da rivedere, con un commento dell'AI preparato in blocco il venerdi'
notte. Il 12 dicembre 2026 la persona ha deciso che il report resta settimanale mentre il
commento AI delle schede della watchlist passa a ogni due settimane, per restare nel limite
di 16 $ al mese.

## Decisione

- **Settimana**: dal sabato al venerdi', ora di Roma. Il venerdi' vale solo dopo le 22:00
  (chiusura di Wall Street): un PC acceso il venerdi' mattina prepara il report della
  settimana prima, mai uno con dati non ancora esistenti. Tutti i dati sono letti "noti a
  venerdi' 23:59" (schede, prezzi, avvisi, portafoglio simulato).
- **Fatti calcolati da Python** (`engines/report/weekly.py`, puro; lettura in
  `analysis/weekly_report.py`):
  - rendimento totale della settimana di ogni titolo della watchlist (i tre migliori e i
    tre peggiori) e degli indici di riferimento; niente numero se l'ultima chiusura ha piu'
    di 5 giorni;
  - schede decisionali cambiate: zona, giudizio o valore Base oltre il 5% (stessa valuta),
    titoli nuovi;
  - titoli sotto il Bear o in zona di ingresso con giudizio valutabile;
  - avvisi registrati nella settimana; portafoglio simulato (settimana e dall'inizio,
    contro il benchmark); decisioni del diario da rivedere; spesa AI del mese.
- **Commento di Claude**: Sonnet 5.5 (`IIP_AI_MODEL_REPORT`), un solo invio in blocco
  (Batch API, meta' prezzo), istruzioni fisse nel prompt di sistema con punto di cache,
  fatti come pacchetto di evidenze compatto (testi gia' formattati), sintesi della
  settimana prima solo come contesto (analisi incrementale), risposta strutturata breve
  (una o due frasi di sintesi, al massimo tre cose da guardare, conclusione). Passa dal
  validatore dei numeri: le frasi con numeri non presenti nelle evidenze citate vengono
  tolte. Costo atteso circa 0,01 $ a settimana; il limite mensile e' controllato prima
  dell'invio con il costo massimo possibile.
- **Invio**: il job notturno `weekly_report` (anche nel fine settimana) prepara i fatti e
  invia il blocco; il worker controlla ogni 30 minuti tra un aggiornamento e l'altro. Il
  messaggio parte dal sabato alle 8; se Claude non ha risposto entro mezzogiorno di sabato
  parte con i soli numeri (il commento compare poi nella pagina). Senza chiave o oltre il
  limite il report parte comunque, senza commento, e lo dice. Un invio fallito si ritenta
  al controllo successivo; un report inviato non si rimanda.
- **Registro** (migrazione 0012, solo aggiunta): `weekly_report` (fatti, impronta, blocco),
  `weekly_report_sent` (testo inviato, esito); il testo di Claude e' una riga di
  `ai_comment` di tipo `report`, quindi conta nel limite mensile e nella spesa per tipo.
- **Commenti alle schede ogni 14 giorni**: `IIP_AI_COMMENT_EVERY_DAYS=14` (prima 7); il
  venerdi' l'invio parte solo se l'ultimo e' di almeno 12 giorni prima (2 di margine per
  un PC acceso un giorno prima o dopo).
- Pagina "Report" con lo storico dei report, comando `iip report-settimanale [--forza]
  [--invia]`, API `GET/POST /api/v1/weekly-reports` (il POST rifa' i fatti ma non manda
  niente su Telegram).

## Conseguenze

- Il report e' un riassunto, non un giudizio sulla strategia: una settimana e' troppo
  breve e le istruzioni a Claude lo dicono.
- A PC spento il sabato il messaggio parte alla prima accensione successiva (stessa regola
  di tutti gli aggiornamenti, ADR 0006).
- Le notizie non entrano ancora nel report: arriveranno con il passo N.4 delle notizie
  (ADR 0035).
