# ADR 0069 — Crescita per segmento

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0007 (bilanci normalizzati), ADR 0035 (comunicati SEC)

## Contesto

La checklist (N4) chiede ricavi e crescita per segmento (es. cloud contro il resto). L'API
companyfacts della SEC, usata per i bilanci, restituisce solo i totali: i valori per
segmento stanno nei contesti con dimensione del file XBRL di ogni bilancio annuale.

## Decisione

- Nuova fonte `sec_segments` (ufficiale): elenco dei depositi (`submissions`), poi
  `index.json` della cartella e il file XBRL dell'istanza (`*_htm.xml` dal 2019, `*.xml` prima)
  di 10-K e 20-F.
- Si tengono i fatti con un solo membro sugli assi segmenti operativi, prodotti e servizi,
  aree geografiche (US-GAAP e IFRS), di durata annuale, in valuta: ricavi e utile operativo.
- Primo giro: il bilancio piu' recente e uno ogni tre anni negli ultimi 10 (ogni 10-K riporta
  tre esercizi). Poi solo i bilanci nuovi. Ogni bilancio letto e' registrato anche senza
  segmenti, per non rileggerlo.
- Migrazione 0018: tabelle `segment_filing` e `segment_fact`, solo aggiunta.
- Motore puro `engines/fundamentals/segments.py` (modello 1.0): per esercizio vale il deposito
  piu' recente noto (riesposizioni comprese); esclusi i membri di riconciliazione
  (eliminazioni, consolidato, corporate). Peso sul totale dei membri, crescita dell'ultimo
  anno e media annua fino a 5 anni, margine operativo.
- Job notturno `segments`, comando `iip segmenti [TITOLO ...]`, API
  `GET /instruments/{id}/segments`, scheda "Crescita per segmento" nella pagina del titolo.

## Conseguenze

- Il primo giro scarica 3-4 file XBRL per titolo (pochi MB ciascuno); poi un file l'anno.
- Il peso e' sul totale dei membri elencati: puo' differire dai ricavi consolidati.
- I nomi dei segmenti vengono dal nome tecnico del membro (es. "Greater China"), non
  dall'etichetta del bilancio.
- Le societa' europee senza depositi SEC non hanno segmenti (l'ESEF li riporta raramente
  in forma strutturata).
