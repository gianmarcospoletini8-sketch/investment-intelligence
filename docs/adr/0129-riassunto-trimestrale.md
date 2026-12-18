# ADR 0129 — Ultimo trimestre e riassunto dell'AI

Data: 2026-12-18 · Stato: accettata

## Contesto
Area F della checklist: riassunti AI dei risultati trimestrali. Non abbiamo le stime degli
analisti (a pagamento), quindi il riassunto non puo' dire "sopra o sotto le attese".

## Decisione
- Motore puro `engines/fundamentals/quarter_report.py` (modello 1.0): ultimo periodo
  infrannuale ricostruito da `build_quarters` contro lo stesso periodo dell'anno prima
  (fine entro 23 giorni). Ricavi, utile operativo e netto, flusso operativo e libero (operativo
  meno investimenti), utile per azione diluito, margini con variazione in punti. Nessuna
  crescita su una base negativa o nulla. Ogni voce anche come testo gia' formattato.
- `ai/results_ai.py` (prompt T1): Claude Haiku, sforzo basso, niente ragionamento esteso,
  riceve solo il testo formattato; ogni numero che scrive deve comparire nei dati
  (ADR 0081), altrimenti il testo non e' mostrato. Tipo `trimestrale` in `ai_comment`
  (migrazione 0024); stessi numeri = riuso senza costo.
- `GET /api/v1/instruments/{id}/quarter-report`, `POST .../quarter-report/explain`; sezione
  "Ultimo trimestre" nella pagina del titolo, riassunto solo su richiesta.

## Conseguenze
- Costo tipico intorno a 0,001 USD per riassunto; nessuna esecuzione notturna automatica per
  restare nel limite di 16 USD.
- Per le societa' europee con sola semestrale il periodo e' il semestre.
