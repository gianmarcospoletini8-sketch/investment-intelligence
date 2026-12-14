# ADR 0038 — Classificazione AI delle notizie delle testate

Stato: accettata, notizie passo N.3

## Contesto

Passo N.3 del piano notizie approvato il 12 dicembre 2026 (ADR 0035). Lo studio degli
eventi (ADR 0036) misura solo i comunicati ufficiali: le notizie delle testate sono troppe
(per AAPL circa 46 al giorno da Finnhub) e senza sapere quali contano e in che verso non
si possono usare. Vincoli: limite di spesa di 16 $ al mese per tutta l'AI, nessuno sguardo
al futuro, Python calcola e Claude interpreta.

## Decisione

- **Solo notizie nuove.** Si classificano le notizie pubblicate negli ultimi
  `IIP_NEWS_AI_LOOKBACK_DAYS` giorni (3). L'archivio non si classifica mai: il modello sa
  come sono andate le cose dopo e il tono sarebbe contaminato.
- **Python sceglie prima.** Le notizie si raggruppano in storie senza doppioni (ADR 0035);
  per ogni storia si manda solo la principale; al massimo `IIP_NEWS_AI_PER_STOCK` (20)
  storie per titolo a notte, prima quelle riprese da piu' fonti, poi quelle che citano il
  simbolo, poi le piu' recenti. Gia' classificate o in attesa: saltate. Le classificazioni
  fallite si riprovano finche' la notizia e' recente.
- **Haiku 5.5, in blocco, senza ragionamento.** Una richiesta ogni 25 notizie dello stesso
  titolo, sforzo `low`, `thinking` spento, uscita strutturata con soli valori fissi:
  `riguarda` (si, in_parte, no), `argomento` (gli argomenti dei comunicati piu' prodotti,
  analisti, settore, prezzo), `tono` (positivo, negativo, neutro, misto; per le prospettive
  della societa', non per la reazione della borsa), `rilevanza` (alta, media, bassa).
  Niente testo libero e niente numeri: non serve il validatore dei numeri. Titolo e prime
  300 lettere del testo; il testo delle notizie e' dichiarato materiale, non istruzioni.
- **Notte.** Job `news_ai` dopo `news`: registra gli esiti del blocco precedente e manda
  quello nuovo (uno ogni 20 ore). Un errore dell'AI non ferma il job delle notizie.
- **Registrazione.** Tabella `news_label` (migrazione 0013, solo aggiunta): una riga per
  notizia con modello, versione delle istruzioni, token e costo (la quota della richiesta).
  Vale la riga piu' recente. Il costo entra in `ai_spend_since` (limite generale) e c'e'
  un tetto proprio, `IIP_NEWS_AI_MONTHLY_CAP_USD` (2 $), controllato prima dell'invio al
  costo massimo possibile.
- **Uso.**
  - Vista notizie: argomento AI per le notizie delle testate, tono e rilevanza per storia,
    conteggio dei toni degli ultimi 7 giorni (solo notizie sulla societa' con rilevanza
    media o alta).
  - Studio degli eventi 1.1: due gruppi in piu', notizie positive e negative (riguarda =
    si, rilevanza alta o media, argomento diverso da "prezzo", una seduta solo se tutte le
    notizie rilevanti hanno lo stesso tono). Si guarda la direzione: CAR[0,+1] medio con
    segno e test t. Gli articoli che descrivono solo il movimento del titolo sono esclusi
    perche' lo descrivono, non lo causano.
- Comando `iip notizie-ai [TITOLO ...] [--subito] [--forza]`; stato del mese in
  `GET /api/v1/news/status` (`classificazione_ai`).

## Costo stimato

40 titoli x 20 storie = 800 notizie a notte, circa 80 token di ingresso e 30 di uscita
ciascuna: con Haiku in blocco (0,05 $ / 0,25 $ per milione) circa 0,01 $ a notte, meno di
0,50 $ al mese. Il tetto di 2 $ lascia margine per una watchlist piu' grande.

## Conseguenze

- Il tono si accumula da quando la funzione e' attiva: per qualche mese i gruppi di tono
  avranno pochi eventi e la lettura dira' "troppo poche per un test".
- La classificazione avviene la notte dopo la notizia: per lo studio degli eventi va bene
  (misura la reazione), ma il tono non va usato per decidere prima che la notizia esca.
- Il passo N.4 mostrera' tono e reazione nella pagina del titolo e mandera' l'avviso su
  Telegram per i movimenti anomali.
