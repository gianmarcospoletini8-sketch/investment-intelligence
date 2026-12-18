# ADR 0133 — Costituenti degli indici (S&P 500)

Data: 2026-12-18 · Stato: accettata

## Contesto
Idea dell'utente nella lista dei desideri: una sezione con i costituenti dei grandi indici
(S&P 500, Nasdaq...). Abbiamo gia', per la taratura, il file storico dei periodi di
appartenenza all'S&P 500 (ADR 0032, fonte fja05680/sp500, licenza MIT). Per Nasdaq-100,
FTSE MIB o Euro Stoxx 50 non c'e' una fonte gratuita con lo storico affidabile.

## Decisione
- Motore puro `engines/constituents.py`: membri a una data con la data di ingresso, ingressi
  e uscite in un intervallo (l'inizio del file non conta come ingresso), quota dei membri di
  10 anni prima ancora dentro.
- La data e' l'ultima citata nel file se oggi e' oltre (detto in pagina).
- Nomi dall'elenco SEC corrente per ticker, tenuto in memoria un giorno.
- `GET /api/v1/index/sp500?anni=`; pagina "Indici" con composizione filtrabile, collegamenti
  alle pagine dei titoli e tabella dei cambi.

## Conseguenze
- Nessun peso nell'indice (dato a pagamento). Solo S&P 500.
- Il file va aggiornato a mano (o con il progetto d'origine) per vedere i cambi recenti.
