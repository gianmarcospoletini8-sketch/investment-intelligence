# ADR 0027: avvisi notturni su schede e correlazioni

- Stato: accettata (9 dicembre 2026), Fase 5.3
- Dal progetto della Fase 5 "Decidere meglio" (approvato il 9 dicembre 2026 con le scelte
  predefinite): un messaggio Telegram a notte, solo se c'e' qualcosa, senza ripetizioni.

## Contesto
Le schede decisionali si aggiornano ogni notte, ma nessuno le guarda tutte i giorni. Serve
sapere quando qualcosa di rilevante cambia, senza ricevere rumore: lo stesso avviso ogni
sera smette presto di essere letto.

## Decisione
- **Motore puro** `engines/alerts/rules.py`; composizione `analysis/alerts.py`; job
  notturno `alerts` subito dopo `decisions`; invio con il bot Telegram gia' usato per la
  salute (ADR 0020), dal livello jobs.
- **Avvisi sulle schede**: confronto tra l'ultima scheda del titolo e la precedente, se
  l'ultima e' di meno di 3 giorni fa (recupera le notti a PC spento):
  entrata o uscita dalla zona di ingresso (sotto il Bear compreso); prezzo che scende sotto
  il tuo prezzo di ingresso (o risale sopra); giudizio cambiato; valore Base cambiato di
  oltre il 10% con lo stesso metodo, con la causa principale dalla scomposizione del DCF.
  Due schede di versioni diverse del modello non generano avvisi (cambio di metodo).
- **Correlazioni**: per ogni coppia della watchlist, rendimenti giornalieri totali nei
  giorni in comune; correlazione degli ultimi 60 contro gli ultimi 504; avviso se la
  differenza e' almeno 0,30 e il test di Fisher sulla differenza ha p sotto 0,01. Le
  finestre si sovrappongono, quindi il test e' prudente. Minimo 250 giorni in comune.
- **Ripetizioni**: ogni avviso ha un evento (`ref`, mai inviato due volte) e una chiave
  (`key`, non ripetuta prima di 7 giorni). Tutti gli avvisi della notte in un messaggio.
- **Registro** `alert_log` (migrazione 0008), solo aggiunta, con l'esito dell'invio;
  `GET /api/v1/alerts`, sezione "Avvisi recenti" nella pagina Decisioni, comando
  `iip avvisi [--invia]`. `IIP_ALERTS_ENABLED=false` li spegne.
- **Rischio del portafoglio (VaR oltre il 2%)**: rinviato al portafoglio simulato della
  5.4, perche' oggi non c'e' un portafoglio da sorvegliare.

## Conseguenze
- Un invio fallito non fa fallire il job: l'avviso resta registrato come "non inviato" e
  non si ripete (l'evento e' gia' nel registro); lo si vede nella pagina.
- Con 16 titoli le coppie sono 120: anche con p sotto 0,01 qualche avviso di correlazione
  puo' essere casuale (circa uno ogni qualche notte nel caso peggiore); la soglia di 0,30
  e i 7 giorni senza ripetizioni lo limitano. Con 500 titoli la regola va rivista (Fase 6).
