# ADR 0056 — Consumo AI: pagina e avviso all'80% del limite

Stato: accettata (checklist, ottimizzazione continua dell'uso di Claude, 17 dicembre 2026)

## Contesto

Il limite di spesa per l'API di Claude e' di 16 $ al mese (decisione del 9 dicembre 2026).
Le funzioni che usano Claude ormai sono molte (analisi, commenti alle schede, avvocato del
diavolo, prova alla cieca, report settimanale, classificazione delle notizie) e la pagina
dell'AI mostrava solo il totale del mese. La checklist chiede di vedere costo e token per
funzione, quanto si riusa la cache e un avviso su Telegram all'80% del limite.

## Decisione

- `repo.ai_usage_rows` riunisce in una forma sola le chiamate delle tre tabelle che
  registrano i costi (`ai_analysis`, `ai_comment`, `news_label`): momento, funzione,
  modello, modo (subito o in blocco), token e costo.
- Motore puro `engines/ai_usage.py` (modello 1.0): gruppi per funzione, modello e mese con
  chiamate, costo, costo per chiamata, quota di token di ingresso letti dalla cache e quota
  di chiamate in blocco; stato del limite (ok, attenzione dall'80%, superato) e proiezione
  lineare a fine mese con i giorni trascorsi (ora di Roma).
- Avviso Telegram `consumo_ai` quando la spesa del mese passa l'80% del limite, una volta
  al mese.
- API `GET /api/v1/ai/usage?mesi=12`; pagina **Consumo AI**.
- Nessuna migrazione, nessuna chiamata a Claude.

## Conseguenze

- La proiezione e' lineare: un report o una prova alla cieca a fine mese la sposta.
- Restano da fare, come voci separate: riduzione automatica dei modelli per i lavori
  abituali vicino al limite, resoconto mensile costi contro uso, prova di qualita' prima di
  cambiare modello o formato.
