# ADR 0121 — Import delle operazioni dal broker

Stato: accettata (2026-12-17)

## Contesto
La checklist (N8) chiede di importare le operazioni dal file del broker, per vedere le
posizioni reali con il loro costo e usarle nelle analisi di portafoglio.

## Decisione
- Motore puro `engines/broker_import.py`: legge il CSV (separatore `;` o `,`, decimali con
  virgola o punto), riconosce due formati, "generico" (data, tipo, isin/ticker, quantita,
  prezzo, valuta, commissioni) e l'esportazione "Transazioni" di Degiro (intestazioni italiane
  o inglesi), e scarta le righe non leggibili dicendo perche'.
- Posizioni con il costo medio ponderato, commissioni d'acquisto comprese (metodo del fisco
  italiano); una vendita realizza prezzo meno costo medio meno le sue commissioni; vendere piu'
  di quanto in carico genera un avviso.
- Collegamento agli strumenti noti per ISIN, poi per ticker uguale all'id o a un simbolo
  delle fonti; prezzo attuale = ultima chiusura validata salvata, valore solo se la valuta
  coincide.
- API `POST /api/v1/broker-import` (testo del file, massimo 2 MB). Il file non viene salvato.
- Pagina Portafogli: riquadro "Importa dal broker"; il pulsante mette le posizioni aperte
  come `quantita` tenute ferme nell'ultimo anno (benchmark 60% SPY + 40% EXSA) nel testo del
  portafoglio, per misurarne rischio e andamento.

## Conseguenze
- Il formato Degiro e' scritto dalla documentazione pubblica: da confermare con un file reale.
- Le altre banche (Fineco, Directa, Intesa...) si usano con il formato generico finche' non se
  ne aggiunge il formato.
- Il portafoglio ricavato non e' lo storico reale delle operazioni: e' la fotografia delle
  posizioni di oggi.
