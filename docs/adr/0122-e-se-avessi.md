# ADR 0122 — "E se avessi…"

Stato: accettata (2026-12-17)

## Contesto
La checklist (area C) chiede quanto varrebbe oggi una scelta fatta in passato, con tasse e
costi, per imparare dagli errori.

## Decisione
- Motore puro `engines/what_if.py`: acquisto alla chiusura della prima seduta dopo la data
  scelta, commissione fissa per operazione, dividendi reinvestiti al netto del 26%
  (rendimento di prezzo + quota dividendo x 0,74), imposta di bollo 0,2% l'anno sul valore
  giorno per giorno, vendita all'ultima chiusura nota con 26% sulla plusvalenza; una
  minusvalenza non paga imposte ed e' indicata come compensabile.
- `analysis/what_if.py`: serie as-of dalla fonte preferita, in euro con il cambio BCE;
  stesso calcolo per il riferimento (predefinito SPY). Avvisi quando i prezzi salvati partono
  dopo la data scelta o mancano i cambi.
- API `GET /api/v1/what-if`; pagina "E se avessi…" con tabella a due colonne e grafico.

## Conseguenze
- E' un calcolo sul passato con i soli dati noti oggi: non e' una previsione.
- La ritenuta estera sui dividendi e' assorbita nel 26% complessivo (credito d'imposta).
