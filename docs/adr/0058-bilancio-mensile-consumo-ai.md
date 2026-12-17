# ADR 0058 — Bilancio mensile di Claude: costo contro uso

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0056 (Consumo AI), ADR 0057 (riduzione automatica)

## Contesto

La checklist chiede un report mensile che metta il costo di Claude accanto all'uso che se
ne fa, per capire dove si spende e se le regole di risparmio funzionano.

## Decisione

- Funzione pura `monthly_review` in `engines/ai_usage.py` (modello 1.2): per il mese chiuso
  totale, chiamate, quota del limite, quota di token dalla cache e di chiamate in blocco; per
  ogni funzione chiamate, costo, costo per chiamata, costo del mese prima e variazione.
- Consigli da regole fisse, solo per funzioni con almeno 5 chiamate nel mese:
  - lavori che possono aspettare (commenti, report, notizie) fatti per lo piu' subito: in
    blocco costerebbero la meta';
  - meno del 30% dei token d'ingresso dalla cache;
  - costo salito di oltre il 50% e di almeno 1 $ rispetto al mese prima.
  - Sul totale: oltre il 90% del limite suggerisce commenti meno frequenti o un limite piu'
    alto; sotto il 30% dice che c'e' margine.
- Nei primi 7 giorni del mese un avviso Telegram (tipo `consumo_ai_mese`, una volta per
  mese) riassume il mese chiuso, le tre voci piu' care e fino a tre consigli.
- La pagina Consumo AI mostra il bilancio del mese scorso con la tabella per funzione.
- Nessuna chiamata a Claude: tutto calcolato in Python dalle righe gia' registrate.

## Conseguenze

- L'"uso" e' misurato con le chiamate registrate (testi prodotti); le chiamate evitate perche'
  i dati non erano cambiati non lasciano traccia e non compaiono.
