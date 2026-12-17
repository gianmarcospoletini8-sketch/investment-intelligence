# ADR 0077 — Probabilità di recessione

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0041 (regimi di mercato), ADR 0076 (premio al rischio implicito)

## Contesto

La checklist (N5) chiede la probabilita' di recessione del modello pubblico della Fed di
New York, basato sulla curva dei tassi.

## Decisione

- Modello della Fed di New York (Estrella e Mishkin): P = Phi(-0,5333 - 0,6330 x spread),
  spread = media mensile del Treasury a 10 anni (FRED DGS10) meno il titolo a 3 mesi (FRED
  DTB3) convertito da tasso di sconto a rendimento equivalente obbligazionario, in punti
  percentuali; probabilita' di recessione 12 mesi dopo. Parametri pubblicati dalla Fed di
  New York (stima 1959-2009), verificati: con lo spread di novembre 2026 (0,74882) il modello
  da' 15,69%, come il file della Fed del 4 dicembre 2026.
- Si mostrano l'ultimo mese completo, il mese in corso (parziale) e il massimo degli
  ultimi 12 mesi, con la storia mensile.
- Motore `engines/regime/recession.py` (modello 1.0), API `GET /recession-probability`,
  scheda nella pagina Regimi. DGS10 entra fra le serie FRED sempre scaricate.

## Conseguenze

- Il valore puo' differire di poco da quello pubblicato (fonte dei tassi diversa).
- E' un indizio con anticipo variabile, non una data: lo si scrive nella pagina.
