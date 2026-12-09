# ADR 0029: AI per le decisioni (commento, avvocato del diavolo, prova dei modelli)

- Stato: accettata (9 dicembre 2026), Fase 5.5
- Dal progetto della Fase 5 "Decidere meglio" (approvato il 9 dicembre 2026) e dalle sei
  regole per risparmiare token approvate l'8 dicembre (piano a 15 EUR al mese, limite 16 $).

## Contesto
La scheda decisionale (ADR 0025) e' calcolata da Python. Serve un commento in parole
semplici, un contraddittorio prima di decidere e la scelta del modello giusto per ogni
compito, con un costo prevedibile e senza che Claude possa inventare numeri.

## Decisione
- **Collegamento** `iip.ai.llm`: modello scelto per compito; istruzioni fisse nel prompt di
  sistema con un punto di cache (identiche per ogni titolo); risposta in output strutturato
  (schema Pydantic); Batch API per i compiti non urgenti; costo con token letti e scritti
  in cache e sconto del 50% in blocco. Reinstradamento lato server solo per Opus nelle
  richieste immediate (Haiku e la Batch API non lo accettano).
- **Pacchetto compatto** `iip.ai.card_pack`: solo la tabella della scheda (prezzo, valori,
  ingresso, zona, giudizio, pilastri, fatti, motivi della confidenza) con id, testo da
  citare, categoria e fonte. Nessuna serie storica, nessun documento.
- **Commento alla scheda** (Sonnet 5.5, sforzo medio, al massimo 6.000 token compreso il
  ragionamento): sintesi, perche', rischi, cosa lo cambierebbe, confidenza. Elenchi corti
  (tagliati oltre 2-3 voci).
  - **Impronta**: giudizio, zona, livelli dei pilastri, confidenza, metodo, valori e fatti
    a 3 cifre, prezzo a gradini del 2%. Se e' uguale all'ultimo commento valido, nessuna
    chiamata.
  - **Incrementale**: se c'e' un commento precedente, Claude lo riceve con le sole voci
    cambiate e lo aggiorna.
  - **In blocco il venerdi' notte** (job `ai_comments`, sabato o domenica se il PC era
    spento): solo le schede cambiate, entro il limite di spesa; gli esiti si registrano alle
    notti successive. `IIP_AI_WEEKLY_COMMENTS=false` lo spegne.
- **Avvocato del diavolo con pre-mortem** (Sonnet; Opus 5.5 se lo chiedi): tesi contraria,
  tre motivi per cui tra un anno la decisione potrebbe essersi rivelata sbagliata, segnali
  di allarme, domande. Se nel diario c'e' una tua tesi sul titolo, Claude la mette alla
  prova (come testo dell'utente, non come evidenza).
- **Prova alla cieca**: lo stesso pacchetto di fino a 10 titoli (settori alternati) a
  Haiku, Sonnet e Opus, una richiesta per testo senza secondo tentativo. Tu voti 1-5 i testi
  con etichette A/B/C mescolate; a voti completi la pagina mostra per modello voto medio,
  frasi tolte dal validatore, errori di natura, token, costo e stima mensile.
- **Validatore** della Fase 2 esteso a ogni schema: numeri copiati dalle evidenze citate,
  natura coerente, confidenza entro il massimo della scheda. Nelle richieste immediate un
  secondo tentativo; poi le frasi non valide vengono tolte (stato "partial").
- **Registro** (migrazione 0010, solo aggiunta): `ai_comment` (testo, modello, token con
  cache, costo, impronta, commento precedente), `ai_batch`, `ai_trial`, `ai_rating`. Il
  limite mensile conta anche questi costi; `IIP_AI_MONTHLY_BUDGET_USD` passa da 5 a 16.
- API `/api/v1/ai/comment`, `/ai/devil`, `/ai/instruments/{id}`, `/ai/comments`,
  `/ai/trial` (+ voti); comandi `iip commento`, `iip avvocato`, `iip prova-modelli`,
  `iip commenti-settimanali`; sezione nella pagina del titolo e pagina "Prova AI".

## Conseguenze
- Costo atteso: circa 0,02-0,04 $ a commento con Sonnet, meta' in blocco; la prova
  costa una volta circa 1-3 $. Il costo vero si legge dopo il primo mese.
- La cache funziona solo sopra i 512 token di prefisso fisso: le istruzioni sono scritte per
  superarli; i token letti dalla cache sono registrati per verificarlo.
- Un commento riusato puo' citare un prezzo vecchio fino a circa il 2%: la pagina mostra la
  data dei dati.
- I risultati del blocco arrivano entro 24 ore e si registrano alla notte successiva
  (il report del sabato della 5.6 dovra' raccoglierli prima).
