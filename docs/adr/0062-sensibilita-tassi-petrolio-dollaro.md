# ADR 0062 — Sensibilita' a tassi, petrolio e dollaro

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0022 (prove di stress), ADR 0028 (benchmark del portafoglio simulato)

## Contesto

La checklist (N3) chiede quanto si muove ogni titolo quando cambiano tasso decennale,
petrolio o cambio. La stessa misura servira' allo "scenario a parole", che traduce uno
scenario in shock su queste variabili.

## Decisione

- Funzioni pure in `engines/portfolio/sensitivity.py` (modello 1.0). Per ogni titolo si fa
  una regressione dei rendimenti settimanali in euro (ultimi 3 anni) su quattro variabili
  insieme:
  - mercato: benchmark del portafoglio simulato (60% SPY + 40% EXSA);
  - tassi: variazione del 10 anni della valuta del titolo (FRED DGS10 o curva BCE AAA);
  - petrolio: rendimento del Brent (FRED DCOILBRENTEU, aggiunta alle serie sempre scaricate);
  - dollaro: rendimento del dollaro in euro, dal cambio BCE.
- Errori standard Newey-West con 2 ritardi; stima "debole" se |t| < 2.
- Una variabile con meno di 52 settimane di dati resta fuori e si dichiara; senza 52
  settimane complete il titolo non si stima.
- Il risultato si legge come movimento per uno shock tipico: mercato -10%, tassi +1 punto,
  petrolio +20%, dollaro +10%.
- API `GET /sensitivities?titoli=`, pagina "Sensibilita'" con tutti i titoli, scheda nella
  pagina del titolo.

## Conseguenze

- Le sensibilita' a parita' di mercato sono piu' piccole e piu' oneste di quelle semplici,
  che confondono il petrolio con l'andamento generale della borsa.
- Per i titoli in dollari la sensibilita' al dollaro comprende la conversione in euro.
- Relazioni instabili nel tempo: descrivono gli ultimi 3 anni, non prevedono.
