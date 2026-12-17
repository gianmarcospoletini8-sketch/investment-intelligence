# ADR 0098 — Note personali sul grafico dei prezzi

Stato: accettata (2026-12-17)

## Contesto
La checklist (N8) chiede di annotare il grafico con date e prezzi ("comprato qui",
"risultati deludenti") per ricordare perche' si e' agito.

## Decisione
- `core/chart_notes.py`: nota = data, prezzo facoltativo (> 0), testo (1-200 caratteri),
  id casuale e ora di creazione; al massimo 200 note per strumento; data nel futuro rifiutata.
- File `config/note_grafico.json` fuori da git, scritto dalla piattaforma come le etichette
  (ADR 0097): sono annotazioni dell'utente, non dati di mercato, e non entrano in alcun calcolo.
- API `GET/POST /api/v1/instruments/{id}/chart-notes`, `DELETE .../chart-notes/{nota}`; solo
  per gli strumenti che hanno una pagina.
- Pagina del titolo: rombi arancioni sul grafico (senza prezzo, sulla chiusura dell'ultimo
  giorno di borsa fino alla data) e riquadro "Le tue note sul grafico" per aggiungere e togliere.

## Conseguenze
- Le note restano sul PC nella cartella config, fuori dal backup del database.
- Il diario delle decisioni resta il posto per le decisioni con motivazioni e verifiche.
