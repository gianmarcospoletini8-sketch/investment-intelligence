# ADR 0099 — Guida al primo avvio

Stato: accettata (2026-12-17)

## Contesto
La checklist (N8) chiede una guida al primo avvio: chi installa la piattaforma deve sapere
quali chiavi e passi mancano senza leggere tutto `docs/PRIMO-AVVIO.md`.

## Decisione
- Motore puro `engines/first_run.py`: 12 passi (SEC, watchlist, primo aggiornamento dei
  prezzi entro 4 giorni, profilo, Tiingo, EODHD, FRED, Finnhub, Telegram, chiave Claude, sua
  scadenza, copia dei backup), ognuno con perche', istruzioni per Windows quando manca e
  link alla pagina giusta. Obbligatori: SEC, watchlist, primo aggiornamento.
- `analysis/first_run.py` legge impostazioni, ultimo job `prices` riuscito e profilo; della
  copia dei backup guarda anche `IIP_BACKUP_COPIA` (nome usato nel file .env).
- API `GET /api/v1/first-run`: dice solo se una chiave c'e', mai il suo valore.
- Pagina Titoli: riquadro "Guida al primo avvio" sempre visibile finche' manca un passo
  obbligatorio; poi si puo' nascondere (memoria del browser).

## Conseguenze
- Nessuna migrazione e nessuna chiamata esterna: la guida non verifica che le chiavi
  funzionino (lo fa `iip check-sources`).
