# ADR 0091 — Copia i maestri: i portafogli 13F dei grandi gestori

Stato: accettata (passo M.3 delle modalita' guidate, ADR 0055)

## Contesto

Per "battere i migliori" si puo' anche provare a seguirli. Ogni gestore americano con piu'
di 100 milioni di dollari in azioni deposita alla SEC, entro 45 giorni dalla fine del
trimestre, il modulo 13F-HR con le sue posizioni. E' pubblico e gratuito; la letteratura
(Cohen, Polk e Silli 2010, "Best ideas") trova che le posizioni piu' pesanti dei gestori
attivi hanno fatto meglio del resto del loro portafoglio.

## Decisione

- `config/maestri.json`: sei gestori con CIK verificati il 2026-12-17 (Berkshire Hathaway,
  Pershing Square, Baupost, Himalaya Capital, Akre, Fundsmith).
- `dal/adapters/sec_13f.py`: elenco dei 13F-HR dal 2013 (anche dai file piu' vecchi di
  `submissions`), tabella informativa XML, posizioni sommate per CUSIP, opzioni e
  obbligazioni (PRN) escluse. Data che conta: l'ora di **accettazione** del deposito.
  Rettifiche (13F-HR/A) non usate: possono contenere solo una parte della tabella.
- `dal/adapters/openfigi.py`: CUSIP -> ticker con OpenFIGI (gratuito, 25 richieste al minuto,
  10 codici per richiesta; quotazione composita USA, azioni ordinarie e ADR preferiti).
  `SourceClient.post_json` per le richieste POST.
- `iip maestri` (`jobs/masters.py`): scarica i depositi nuovi, traduce i CUSIP nuovi,
  scarica da Yahoo i prezzi (15 anni) dei primi 20 titoli di ogni deposito; si puo'
  rilanciare. Salva tutto in un calcolo `maestri_13f` (30 posizioni per deposito, nessuna
  migrazione).
- Strategia `maestri` (strategie 1.2, `engines/decision/strategies.py`): a ogni fine mese,
  per ogni gestore l'ultimo modulo pubblicato entro quel giorno e non piu' vecchio di 9 mesi;
  dei suoi 10 titoli piu' pesanti con prezzi si somma il peso normalizzato; si tengono i 20
  titoli con la somma piu' alta a pesi uguali; si opera solo quando la lista cambia. Anche
  `nucleo_maestri` (70% S&P 500 + 30%). In Taratura con l'universo storico appare se
  `iip maestri` e' stato eseguito; entra fra le candidate al satellite (ADR 0055) e
  nell'Arena (ADR 0090).
- API `GET /api/v1/masters` e sezione "Copia i maestri" nella pagina Arena: lista di oggi e
  ultimo portafoglio di ogni gestore.

## Conseguenze

- Senno di poi: i gestori sono scelti perche' famosi oggi. Per questo la strategia deve
  superare le stesse prove delle altre (entrambe le meta', 10 e 16 anni, Sharpe sgonfiato)
  prima di guidare il satellite, e il risultato va letto con prudenza.
- Societa' non piu' quotate: Yahoo non ne ha i prezzi, quindi escono dalla scelta (il
  riepilogo le elenca). I 13F mostrano solo azioni americane lunghe, in ritardo di 45 giorni.
- Da rilanciare a ogni trimestre (meta' febbraio, maggio, agosto, novembre); la
  automazione e' nel passo M.4.
