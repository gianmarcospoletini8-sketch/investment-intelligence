# ADR 0057 — Riduzione automatica dei modelli vicino al limite

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0029 (AI per le decisioni), ADR 0037 (report settimanale), ADR 0056 (Consumo AI)

## Contesto

Il limite di spesa per l'API di Claude e' 16 $ al mese. Oltre il limite le chiamate si
fermano del tutto. La checklist chiede che, vicino al limite, i lavori di routine passino a
un modello piu' economico, tenendo il modello migliore per le richieste fatte dall'utente.

## Decisione

- Funzione pura `routine_model(configurato, speso, limite, soglia)` in `engines/ai_usage.py`:
  se la spesa del mese ha passato la soglia (`IIP_AI_DOWNGRADE_SHARE`, 0,80) il modello
  scende di un gradino della stessa generazione: Opus -> Sonnet -> Haiku. Haiku resta Haiku.
- Si applica solo ai lavori che partono da soli:
  - commenti in blocco alle schede (`submit_weekly`): il blocco registra il modello usato;
  - report settimanale (Sonnet -> Haiku).
- Non si applica a: analisi AI, commento e avvocato del diavolo chiesti col pulsante, prova
  alla cieca. La classificazione delle notizie usa gia' Haiku e ha un tetto proprio.
- Col modello ridotto un commento precedente con gli stessi dati resta valido anche se fatto
  con un altro modello: niente rifacimenti solo per il cambio di modello.
- La pagina Consumo AI mostra soglia, se la riduzione e' attiva e il modello di ogni lavoro.
  L'avviso Telegram all'80% lo dice quando la riduzione e' attiva.
- Il controllo del limite resta come prima: oltre il 100% le chiamate si fermano.
- `IIP_AI_DOWNGRADE_SHARE` a 1 o piu' spegne la riduzione.

## Conseguenze

- Nell'ultima parte di un mese caro commenti in blocco e report costano circa un ventesimo
  (Haiku 0,10/0,50 $ contro Sonnet 2/10 $ per milione di token), con testi probabilmente
  meno accurati; il validatore dei numeri resta lo stesso.
- Il modello usato e' gia' salvato in ogni riga e blocco, quindi la pagina Consumo AI mostra
  quanto e' stato speso con ciascun modello.
