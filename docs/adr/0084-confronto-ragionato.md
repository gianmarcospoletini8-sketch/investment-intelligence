# ADR 0084 — Confronto ragionato tra due titoli

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0029 (AI sulle schede), ADR 0081 (verifica dei numeri dell'AI), ADR 0083

## Contesto

Quando due titoli sembrano interessanti, la checklist (N6) chiede che Claude li confronti
sugli stessi numeri, a circa 0,10 $ per confronto.

## Decisione

- Python (`engines/compare.py`) mette in fila le stesse voci delle due schede decisionali
  piu' recenti (giudizio, zona, distanza dal Base e dal prezzo di ingresso, pilastri,
  ROIC, margini, crescita, debito, P/E, rendimento FCF, rischio, andamento, confidenza),
  con il testo gia' formattato del pacchetto di evidenze (ADR 0029). Dove la direzione e'
  chiara (ROIC piu' alto, debito piu' basso...) dice chi e' avanti; differenze sotto il 2%
  = pari; per beta, WACC, giudizio e zona non sceglie.
- Claude (modello delle analisi di routine, Sonnet, sforzo delle schede, senza
  ragionamento esteso, istruzioni C1) riceve solo quella tabella e scrive: sintesi (3
  frasi), fino a 5 punti con tema, a favore di chi e perche', e il dato da controllare.
  Non puo' contraddire "meglio", non dice cosa comprare.
- Schema comune `ai/one_shot.py` (usato anche da "cosa mi sono perso"): riuso con stessi
  dati, modello e istruzioni; limite mensile controllato prima; verifica dei numeri
  (ADR 0081): un numero assente dai dati nasconde il testo (stato `partial`). Salvato in
  `ai_comment` con tipo `confronto`, soggetto `A|B`.
- API `GET /api/v1/compare?a=&b=` e `POST /api/v1/compare/explain {a, b}`; pagina
  `/confronto` con due menu e la tabella; il commento parte solo dal pulsante.

## Conseguenze

- Costo stimato 0,02-0,05 $ a confronto (circa 3.000 token in ingresso, 500 in uscita),
  sotto la stima della checklist.
- Confronta solo titoli con una scheda decisionale; se una delle due non e' valutabile la
  tabella si vede ma il commento AI non parte.
