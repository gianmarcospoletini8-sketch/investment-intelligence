# ADR 0134 — Posizioni corte (short interest)

Data: 2026-12-18 · Stato: accettata

## Contesto
Area D della checklist: quanto un titolo e' venduto allo scoperto. La FINRA pubblica i file
quindicinali (cdn.finra.org) e un'API, ma nessuno dei due e' raggiungibile da qui e il
formato non e' verificabile; in Europa le autorita' pubblicano solo le singole posizioni
nette sopra lo 0,5%, ognuna nel proprio formato.

## Decisione
- Fonte: Yahoo Finance via yfinance (gia' usato per i prezzi), campi `sharesShort`,
  `sharesShortPriorMonth`, `dateShortInterest`, `shortRatio`, `shortPercentOfFloat`,
  `sharesPercentSharesOut`. Natura `observed` (non ufficiale), soggetto `SHORT:<titolo>`,
  periodo = giorno di riferimento della rilevazione.
- Job notturno `short_yahoo` sui titoli con emittente: salva solo se il giorno di
  riferimento e' nuovo, cosi' lo storico cresce di una riga ogni due settimane.
- Dati scartati: senza data o futuri (in quarantena), frazioni oltre il 500%.
- Lettura (`engines/short_interest.py`): livello alto (>= 10% del flottante o >= 5 giorni
  per ricoprire), basso (<= 3%), medio; variazione dalla rilevazione precedente; dato vecchio
  oltre 45 giorni.
- `GET /api/v1/instruments/{id}/short-interest`, sezione nella pagina del titolo.

## Conseguenze
- Da verificare sul PC che Yahoo restituisca i campi (il formato puo' cambiare: se manca
  tutto, il controllo di salute segnala il job).
- Per i titoli europei di solito nessun dato; lo diciamo in pagina.
