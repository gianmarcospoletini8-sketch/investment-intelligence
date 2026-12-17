# ADR 0053 — Tesi rotta: condizioni misurabili nel diario

Stato: accettata (checklist N3 "Tesi rotta", 17 dicembre 2026)

## Contesto

Il diario (ADR 0028) chiede a ogni decisione "cosa ti farebbe cambiare idea", ma in testo
libero: nessuno lo rilegge finche' non arriva la revisione a 3 mesi, e intanto la ragione
dell'acquisto puo' essere gia' sparita. La checklist chiede che ogni acquisto abbia
condizioni scritte ("rialzo fino al valore Base sopra il 20%") e che, se una salta, arrivi
un avviso.

## Decisione

- Ogni decisione del diario puo' portare fino a 8 **condizioni misurabili**: metrica,
  "almeno" o "al massimo", soglia. Metriche, tutte lette dall'ultima scheda salvata del
  titolo (ADR 0025), senza ricalcoli: rialzo fino al valore Base, punteggi di qualita' e di
  rischio, ROIC meno WACC, margine operativo, crescita dei ricavi, debito netto su EBITDA,
  rendimento del flusso di cassa libero, prezzo su utili, variazione dal prezzo del giorno
  della decisione (prezzo di quotazione, stessa valuta del diario).
- Stato di ogni condizione: **regge**, **rotta**, oppure **non misurabile** se oggi la
  scheda non ha il dato (mai trattato come rotto).
- Le condizioni si salvano nella colonna `conditions` di `journal_entry` (migrazione 0015,
  solo aggiunta): sulla decisione e sulle correzioni. Vale l'ultima correzione che le ha
  toccate; una correzione con lista vuota le toglie.
- Ogni notte, per l'**ultima decisione di ogni titolo** (le precedenti sono superate), una
  condizione rotta genera l'avviso Telegram `tesi_rotta`, una volta per condizione e
  soglia: correggendo la soglia, la nuova puo' avvisare di nuovo.
- Motore puro `engines/paper/thesis.py` (modello 1.0); composizione in
  `analysis/paper.py`; API: campo `condizioni` in `POST /api/v1/journal` e
  `POST /api/v1/journal/{id}/correction`, stato in `GET /api/v1/journal`. Pagina Diario:
  condizioni nel modulo, stato accanto a ogni decisione, riquadro "Tesi rotte".

## Conseguenze

- Una condizione rotta non dice di vendere: dice che il motivo scritto allora non vale
  piu' e che la decisione va riletta.
- Le metriche dipendono dalla scheda notturna: se un titolo non e' valutabile le
  condizioni restano "non misurabili".
- Non financial advice.
