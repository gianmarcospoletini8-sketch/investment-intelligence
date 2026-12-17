# ADR 0097 — Più liste con etichette personali

Stato: accettata (2026-12-17)

## Contesto
La checklist (N8) chiede più watchlist con etichette ("dividendi", "da studiare", "Europa").
La watchlist decide cosa si scarica ogni notte: duplicarla in piu' file complicherebbe gli
aggiornamenti e i calcoli.

## Decisione
- Una sola watchlist per gli aggiornamenti; le "liste" sono etichette personali sugli
  strumenti, salvate in `config/etichette.json` (fuori da git, scritto dalla piattaforma come
  `watchlist_aggiunti.json`).
- Un'etichetta si mette su qualunque strumento noto (watchlist o universo storico); non
  cambia cosa si scarica. Massimo 10 etichette per strumento, 30 caratteri ciascuna; doppioni
  con maiuscole diverse si uniscono e riprendono la scrittura gia' usata.
- API: `GET /api/v1/labels`, `PUT /api/v1/labels/{id}` (lista vuota = toglie); l'elenco
  generale espone `etichette` per ogni riga.
- Pagina Titoli: filtro "Ogni etichetta", colonna Etichette con modifica in linea (separate da
  virgole); un clic su un'etichetta filtra la lista.
- Nessuna migrazione: sono preferenze dell'utente, non dati di mercato.

## Conseguenze
- Il file non entra nel backup del database: e' nella cartella config del PC.
