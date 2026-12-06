# ADR 0011: Interfaccia web Next.js

- Stato: accettata (6 dicembre 2026), Fase 2 parte 2

## Decisioni
- Next.js (App Router) con React e TypeScript in `frontend/`, servizio `web` di
  docker-compose su 127.0.0.1:3000. Il browser parla solo con Next, che inoltra `/api` al
  backend (`IIP_API_URL`, fissato durante la build: `http://api:8000` in Docker). Nessuna
  chiave o segreto arriva al browser.
- Pagine: titoli seguiti, pagina del titolo (prezzi, bilanci e indici, valutazione,
  multipli, analista AI), storico dei calcoli e singolo calcolo. Ogni pagina ha la vista
  "dati noti al" che passa `as_of` all'API.
- Grafici con Plotly (`plotly.js-dist-min`, caricato solo nel browser): prezzi a linea,
  scenari Bear/Base/Bull a barre con il prezzo come riferimento, sensitivita' come mappa
  divergente attorno al prezzo (blu sopra, rosso sotto, grigio vicino) con il valore
  scritto in ogni cella.
- Ogni numero mostra natura (ufficiale, osservato, calcolato, ipotesi) e fonte; nelle
  analisi AI ogni numero citato apre la sua evidenza con fonte e numero del calcolo.
- Le pagine leggono l'ultimo calcolo salvato; ricalcolare e' un'azione esplicita, che
  aggiunge una riga allo storico.
- Formattazione all'italiana identica a quella del pacchetto di evidenze (test in
  `frontend/lib/format.test.ts`).
