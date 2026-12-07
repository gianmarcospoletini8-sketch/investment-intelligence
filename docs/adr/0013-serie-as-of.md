# ADR 0013: serie as-of, rendimenti calcolati dagli eventi, trimestri e TTM

- Stato: accettata (7 dicembre 2026), Fase 3.1
- Design della Fase 3: documento "Fase 3 — Design: analisi quantitativa, tecnica e screener"

## Contesto
Analisi tecnica, statistiche, backtest e screener devono usare gli stessi prezzi, costruiti
senza look-ahead. Una serie gia' rettificata scaricata oggi (es. Yahoo) contiene gli split e
i dividendi successivi alla data di un backtest. Lo screener e i fattori servono anche dati
degli ultimi dodici mesi (TTM), che la SEC non pubblica: il quarto trimestre va ricostruito.

## Decisione
- Nuovo pacchetto `iip.engines.series`, unico punto da cui i moduli della Fase 3 leggono i
  prezzi. Funzioni pure che ricevono barre ed eventi e una data as-of, e scartano da sole
  cio' che ha `known_at` successivo (non si fidano del chiamante).
- **Rendimento totale dagli eventi** (convenzione CRSP): `r = s * (P + D) / P_prec - 1` su
  prezzi grezzi; rendimento di prezzo senza `D`. Si usano solo eventi della stessa fonte
  delle barre. I livelli rettificati si ricostruiscono a ritroso, per ogni data as-of.
- Prezzi gia' rettificati: per split accettati con qualita' ridotta (0,9), split non
  riapplicati; per split e dividendi senza rendimento di prezzo (0,85); rettifica
  sconosciuta rifiutata.
- **Nessun riempimento**: fino a 2 giorni feriali senza seduta sono festivita'; oltre, il
  rendimento resta nel livello ma esce dalle statistiche e il buco e' dichiarato.
- **Qualita' della serie** = fonte (punteggio esistente) x copertura x rettifica x buchi x
  aggiornamento; ogni fattore e motivo e' visibile.
- **Trimestri e TTM** (`engines/fundamentals/quarterly.py`): sottoperiodi dalle date dei
  progressivi; voce di flusso riportata o differenza tra progressivi (natura `derived`);
  quarto trimestre = esercizio meno 9 mesi; semestri per chi pubblica solo la semestrale;
  EPS e azioni medie mai per differenza ne' nel TTM; TTM = esercizio se dopo non ci sono
  periodi infrannuali.
- **Capitalizzazione as-of**: azioni dalla copertina del deposito (o dal bilancio) noto a T,
  corrette per gli split successivi, per il prezzo grezzo di T.
- Comando `iip serie` ed endpoint `GET /api/v1/instruments/{id}/series`.

## Conseguenze
- Ogni motore della Fase 3 deve avere un test "dati futuri modificati, risultato fino a T
  identico" (qui con Hypothesis su serie ed eventi casuali).
- I titoli europei con soli prezzi Yahoo hanno qualita' piu' bassa finche' non c'e' una
  fonte di prezzi grezzi.
- Per emittenti con piu' classi di azioni la copertina puo' riportare una sola classe:
  segnalato quando differisce dal bilancio di oltre il 10%.
- Dettagli e formule: [`METHODOLOGY-quant.md`](../METHODOLOGY-quant.md).
