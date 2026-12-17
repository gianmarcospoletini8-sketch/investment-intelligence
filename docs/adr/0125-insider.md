# ADR 0125 — Operazioni degli insider (moduli SEC 4 e 5)

Stato: accettata (2026-12-17)

## Contesto
La checklist (area D) chiede gli acquisti dei dirigenti e i movimenti dei grandi fondi. Il
13F (grandi fondi) e' del thread delle modalita' guidate; qui solo gli insider.

## Decisione
- Fonte: "Insider Transactions Data Sets" della SEC, un file zip per trimestre con le
  tabelle dei moduli 3/4/5 in testo separato da tabulazioni. Si leggono SUBMISSION,
  REPORTINGOWNER e NONDERIV_TRANS (solo azioni, non derivati), solo per i CIK della
  watchlist, solo moduli 4, 4/A, 5, 5/A. Dal 2026 T2 la SEC usa un percorso nuovo: si
  provano entrambi.
- Scelta del data set invece di leggere ogni modulo 4: una richiesta per trimestre al posto
  di migliaia; il prezzo e' un ritardo fino al trimestre successivo (detto nella pagina).
- Migrazione 0023: tabelle `insider_trade` (una riga per operazione, chiave numero di
  deposito + riga) e `insider_quarter` (trimestri letti), entrambe di sola aggiunta.
  Conoscenza = inizio del giorno dopo il deposito (ora di New York).
- Job notturno `insider`: gli ultimi 8 trimestri chiusi non ancora letti, al massimo 2 per
  sera; un trimestre non ancora pubblicato si riprova la sera dopo. Comando
  `iip insider [--trimestri N] [--rileggi]`.
- Motore puro `engines/insider.py`: acquisti sul mercato (P) e vendite (S) degli ultimi 12
  mesi per numero, insider distinti e controvalore; "grappoli" = almeno 3 insider diversi
  che comprano entro 30 giorni; assegnazioni, esercizi, tasse e regali contati a parte.
- API `GET /api/v1/instruments/{id}/insider`; riquadro nella pagina del titolo.

## Conseguenze
- Non verificato sui file reali dal contenitore di sviluppo (sec.gov non raggiungibile):
  da provare sul PC con `iip insider`.
- Un titolo aggiunto dopo che un trimestre e' stato letto non ne ha le operazioni finche' non
  si lancia `iip insider --rileggi`.
