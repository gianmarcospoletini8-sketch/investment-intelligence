# ADR 0128 — Domanda in italiano tradotta in screen

Data: 2026-12-18 · Stato: accettata

## Contesto
Area F della checklist: scrivere lo screen come JSON e' scomodo per chi non e' sviluppatore.
L'utente vuole poter chiedere "aziende poco indebitate con ROIC alto e a buon prezzo".

## Decisione
- `ai/screen_ai.py` (prompt Q1): Claude (modello di routine, sforzo basso, niente
  ragionamento esteso) riceve solo la domanda e l'elenco chiuso dei campi con tipo, unita' e
  descrizione; risponde con filtri strutturati, una spiegazione delle soglie scelte e cosa non
  si puo' tradurre. Il nome del campo e' un elenco chiuso nello schema.
- Python converte la risposta nella stessa `ScreenSpec` del file JSON: unita' obbligatorie e
  campi esistenti. Una traduzione non valida non e' mostrata.
- La traduzione riempie l'editor della pagina Screener: l'utente la vede e la esegue. Il
  calcolo resta di Python sui dati salvati.
- Salvata in `ai_comment` con il nuovo tipo `domanda` (migrazione 0024, che aggiunge anche
  `trimestrale` per ADR 0129); stessa domanda (spazi e maiuscole ignorati) = riuso senza
  costo; limite mensile controllato prima.
- `POST /api/v1/screener/question`.
- Corretto anche un difetto: l'alias `StructuredDep` era definito dopo gli endpoint che lo
  usano, che lo leggevano come parametro di query obbligatorio (422 sempre) per i testi AI
  di "perche' si e' mosso", "cosa mi sono perso", "confronto ragionato" e "bilancio del
  trimestre". Un test controlla che nessuna dipendenza finisca tra i parametri di query.

## Conseguenze
- Costo tipico sotto 0,01 USD a domanda.
- Concetti senza campo (settore, paese, dividendo) finiscono in "non tradotto".
