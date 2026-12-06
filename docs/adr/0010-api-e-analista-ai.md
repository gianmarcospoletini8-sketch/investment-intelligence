# ADR 0010: API per l'interfaccia e AI Research Analyst con validatore dei numeri

- Stato: accettata (6 dicembre 2026), Fase 2 parte 1
- Attua: ADR 0004 (Python calcola, Claude interpreta)

## Contesto
La Fase 2 aggiunge l'interfaccia web e l'analista AI. L'interfaccia ha bisogno di un'API
sopra i motori della Fase 1; l'analista deve spiegare i risultati senza poter introdurre
numeri che la piattaforma non ha calcolato o letto da una fonte.

## Decisioni

### API v1 (`iip.api`)
- Gli endpoint riusano `iip.analysis.reports`, la stessa implementazione dei comandi
  `iip valuta`, `iip multipli` e `iip fondamentali`: stessi dati as-of, stessa
  registrazione in `calc_run`. Il parametro `as_of` (AAAA-MM-GG) e' disponibile ovunque.
- La watchlist passa in `iip.core.watchlist` (prima era nei job), cosi' l'API la legge
  senza dipendere dal livello dei job.
- L'API resta raggiungibile solo da 127.0.0.1.

### Pacchetto di evidenze (`iip.ai.evidence`)
- Costruito da un `calc_run` di valutazione (e, se indicato, da uno dei multipli). Ogni
  evidenza ha id, descrizione, valore, **testo gia' formattato** all'italiana
  ("8,4%", "182,35 USD", "391,04 mld USD", "24,3x"), natura e fonte, e il numero del
  calcolo da cui viene.
- Categoria per la presentazione: `dato` (ufficiale/osservato), `calcolo` (derivato dalla
  piattaforma), `ipotesi` (ipotesi, stime, previsioni). Le ipotesi degli scenari DCF sono
  sempre `ipotesi`.
- **Confidenza massima** calcolata da Python, non da Claude: ogni problema conta 1 (input
  chiave che e' un'ipotesi: beta, aliquota, costo del debito; ogni avviso del calcolo;
  valore terminale oltre il 75% nello scenario Base; DCF inverso non risolto).
  0 problemi = alta, 1-2 = media, 3 o piu' = bassa.

### Risposta e validatore (`iip.ai.schema`, `iip.ai.validator`)
- Claude risponde con un output strutturato (`AnalisiAI`): sezioni di affermazioni, ognuna
  con testo, evidenze citate e natura (`dato`, `calcolo`, `ipotesi`, `interpretazione`),
  piu' confidenza e motivazione.
- Regole: id citati esistenti; ogni numero del testo deve comparire identico nel testo o
  nella descrizione di un'evidenza citata (niente arrotondamenti, somme o percentuali
  nuove); numeri senza evidenze rifiutati; natura non piu' forte delle evidenze; confidenza
  non oltre il massimo.
- Errore: Claude riceve l'elenco delle violazioni e riscrive una volta. Se sbaglia ancora,
  le affermazioni non valide vengono tolte e l'analisi e' `partial`.
- Limite noto: il segno non e' verificato (un calo del 5,0% e' scritto senza il meno).

### Chiamata a Claude (`iip.ai.client`)
- SDK ufficiale `anthropic`, modello predefinito `claude-opus-5-5` con sforzo `medium`
  (impostabili: `IIP_AI_MODEL`, `IIP_AI_EFFORT`), `max_tokens` 16000. Nessuno strumento:
  Claude non legge il database, non naviga, non esegue azioni. Unico modulo che importa
  `anthropic` (test di architettura).
- In caso di rifiuto dei filtri di sicurezza (falsi positivi possibili su testi finanziari)
  e' attivo l'instradamento automatico lato server verso un altro modello
  (`fallbacks: "default"`); un rifiuto finale e' registrato come `refused`.

### Spesa e registro
- `ai_analysis` (migrazione 0004, sola aggiunta): pacchetto, risposta, esito del
  validatore, token e costo stimato dal listino.
- **Limite mensile** `IIP_AI_MONTHLY_BUDGET_USD` (predefinito 5 dollari): un'analisi parte
  solo se la spesa del mese piu' il costo massimo possibile di due tentativi sta nel
  limite. Il limite della piattaforma si aggiunge a quello che si imposta nella console
  di Anthropic, che resta la protezione definitiva.

## Conseguenze
- Un numero scritto dall'AI e' sempre riconducibile a un calcolo salvato e alla sua fonte.
- Il testo dell'AI e' piu' rigido (numeri copiati, quantita' piccole a parole): e' il prezzo
  della verificabilita'.
- La chiave dell'API sta solo nel file `.env` sul computer dell'utente.
