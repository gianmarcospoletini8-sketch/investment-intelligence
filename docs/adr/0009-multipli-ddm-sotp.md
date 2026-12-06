# ADR 0009: multipli comparabili, modello dei dividendi e somma delle parti

- Stato: accettata (6 dicembre 2026)

## Contesto
Il DCF (ADR 0007, 0008) non basta per tutti i casi: servono un controllo di mercato
(multipli dei concorrenti), un modello per le societa' che distribuiscono dividendi stabili
(banche, assicurazioni, utility) e uno per i gruppi con attivita' molto diverse.

## Decisione
- **Multipli** (`engines/valuation/multiples.py`): P/E, P/B, P/FCF sul capitale; EV/EBITDA
  ed EV/ricavi sul valore d'impresa (EV = capitalizzazione + debito netto + minoranze).
  Denominatori non positivi: multiplo vuoto con motivo. Statistiche dei concorrenti:
  mediana e quartili (almeno 3 concorrenti), mai la media. Prezzo convertito nella valuta
  del bilancio di ciascuna societa', quindi i multipli sono confrontabili tra valute.
  Concorrenti senza dati: esclusi con il motivo. Esercizi distanti oltre 270 giorni: avviso.
- **DDM** (`engines/valuation/ddm.py`): Gordon, due stadi, modello H. Nel comando
  `iip valuta` si calcola il due stadi: dividendo per azione degli ultimi 12 mesi dalle
  date di stacco (uno per data), altrimenti dividendi pagati / azioni del bilancio; costo del
  capitale proprio dal CAPM del WACC; primo stadio di 5 anni alla crescita sostenibile
  (ROE mediano x (1 - payout mediano) degli ultimi 3 esercizi, limitata a 0-15%); poi la
  crescita terminale dello scenario base.
- **SOTP** (`engines/valuation/sotp.py`): i dati di segmento non sono nei fatti XBRL che
  scarichiamo (sono dimensionali), quindi i segmenti si descrivono in un file JSON con un
  Input etichettato per ogni numero (`config/sotp_esempio.json`). Metodi: multiplo su una
  grandezza o valore dato; sconto holding facoltativo. Un'ipotesi senza motivazione genera
  un avviso.
- I confronti per multipli vengono registrati in `calc_run` come le valutazioni DCF.

## Conseguenze
Tre metodi indipendenti permettono di confrontare il DCF con il mercato e con i dividendi.
La qualita' dei multipli dipende dalla scelta dei concorrenti (campo `peers` della watchlist).
La SOTP richiede dati di segmento inseriti a mano finche' non si leggono i fatti dimensionali.
