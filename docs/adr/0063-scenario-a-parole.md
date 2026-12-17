# ADR 0063 — Scenario a parole

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0022 (prove di stress), ADR 0062 (sensibilita'), ADR 0056 (Consumo AI)

## Contesto

La checklist (N3) chiede di descrivere uno scenario a parole ("petrolio a 150") e vederne
l'effetto sul portafoglio: Claude traduce lo scenario in shock, Python calcola l'impatto.

## Decisione

- Claude (modello abituale, Sonnet; sforzo basso; una sola chiamata, pochi centesimi)
  restituisce solo uno schema: titolo, quattro shock (borse %, tassi a 10 anni in punti
  base, Brent %, dollaro contro euro %), ipotesi e parti non traducibili. Niente impatto,
  niente titoli.
- Python taglia gli shock fuori dai limiti (borse +-60%, tassi +-400 pb, petrolio -80% /
  +200%, dollaro +-40%) e lo dice.
- Impatto (funzioni pure in `engines/portfolio/scenario.py`): movimento di ogni titolo =
  somma di pendenza x shock con le sensibilita' dell'ADR 0062; banda +-2 errori standard
  combinati come indipendenti; portafoglio simulato pesato sui titoli stimati, con la quota
  coperta dichiarata. Le borse dello scenario sono applicate al benchmark del simulato.
- La traduzione si salva tra i testi AI (`ai_comment`, tipo `scenario`, migrazione 0017) con
  token e costo, cosi' compare nella pagina Consumo AI. La stessa frase (a meno di
  maiuscole e spazi) con lo stesso modello non si richiede due volte.
- Gli shock si possono correggere a mano e ricalcolare senza AI
  (`POST /scenario/impact`).
- API `POST /scenario`, `POST /scenario/impact`, `GET /scenario/history`; pagina "Scenari".

## Conseguenze

- L'impatto e' lineare e usa relazioni del passato recente: va letto come ordine di
  grandezza. Le parti dello scenario che le quattro variabili non colgono sono elencate.
