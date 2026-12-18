# ADR 0130 — Esportare una pagina in PDF ed Excel

Data: 2026-12-18 · Stato: accettata

## Contesto
Area G della checklist: portare fuori i numeri (stampare una scheda, rielaborare uno screen
in Excel). Una libreria per scrivere .xlsx o .pdf lato server aggiungerebbe dipendenze e un
formato per ogni pagina.

## Decisione
- Due pulsanti nell'intestazione di ogni pagina.
- **PDF**: la stampa del browser (Ctrl+P, "Salva come PDF") con un foglio di stile di stampa
  che toglie menu, pulsanti e moduli e non spezza le schede.
- **Excel**: tutte le tabelle visibili della pagina in un solo file CSV, ciascuna preceduta
  dal titolo della sua sezione; separatore ";" e testo cosi' come appare (virgola decimale),
  con BOM UTF-8, come lo apre Excel in italiano. Nome file = titolo della pagina + data.
- Nessun nuovo endpoint: esce esattamente cio' che l'utente vede, con le stesse date e note.

## Conseguenze
- I grafici escono solo nel PDF. Le tabelle caricate su richiesta (pulsanti) vanno aperte
  prima di esportare.
- I numeri nel CSV sono testo formattato ("12,5%"): Excel in italiano li riconosce come
  numeri nella maggior parte dei casi, le percentuali e le valute possono restare testo.
