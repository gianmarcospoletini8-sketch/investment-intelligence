# ADR 0059 — Controllo di qualita' prima di cambiare modello o formato

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0029 (prova alla cieca, validatore), ADR 0056-0058 (Consumo AI)

## Contesto

Per risparmiare si puo' passare a un modello piu' economico o cambiare le istruzioni (il
formato dei testi). La checklist chiede di verificare la qualita' prima di farlo, invece di
accorgersene dopo settimane di testi peggiori.

## Decisione

- Funzioni pure in `engines/ai_quality.py` (modello 1.0). Per ogni lavoro si raggruppano i
  testi degli ultimi 180 giorni per coppia (modello, versione delle istruzioni):
  - testi falliti (errore o rifiuto);
  - quota di frasi tolte dal validatore dei numeri;
  - voto medio della prova alla cieca, quando c'e'.
- Il riferimento e' la coppia con piu' testi in produzione, diversa da quella in uso.
- Esiti della coppia in uso:
  - `da_provare`: meno di 10 testi (4 per il report settimanale);
  - `primo`: pochi testi e nessun riferimento;
  - `bocciato`: oltre il 10% di testi falliti, oltre il 20% di frasi tolte, piu' di 5 punti
    di frasi tolte sopra il riferimento, o voto medio piu' basso di oltre mezzo punto;
  - `approvato` altrimenti.
- Commenti alle schede: se il modello configurato e' `bocciato`, oppure `da_provare` con un
  riferimento di un altro modello, i commenti in blocco restano col modello di riferimento.
  La prova alla cieca (10 titoli per modello) raccoglie i testi che servono a giudicarlo.
- Report settimanale e notizie non hanno una prova alla cieca: per loro solo controllo,
  pagina e avviso.
- Un cambio di sola versione delle istruzioni non puo' tornare indietro (le vecchie istruzioni
  non sono piu' nel codice): si controlla e si avvisa.
- Avviso Telegram `qualita_ai` quando un lavoro e' bocciato, una volta per modello e versione.
- La riduzione automatica vicino al limite (ADR 0057) si applica dopo il controllo: e' una
  misura d'emergenza e puo' usare un modello non ancora provato.
- La pagina Consumo AI mostra esito, misure e riferimento di ogni lavoro.

## Conseguenze

- Cambiare `IIP_AI_MODEL_ROUTINE` non basta: serve una prova alla cieca superata.
- Le soglie sono prudenti e da rivedere dopo le prime prove vere.
