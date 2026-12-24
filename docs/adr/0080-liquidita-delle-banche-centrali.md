# ADR 0080 — Liquidità delle banche centrali

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0041 (regimi di mercato), ADR 0075-0077 (altri indicatori di mercato)

## Contesto

La checklist (N5) chiede l'andamento dei bilanci di Fed e BCE accanto ai mercati.

## Decisione

- Serie FRED sempre scaricate: WALCL (attivo della Fed, milioni di $, settimanale),
  WTREGEN (conto del Tesoro presso la Fed), RRPONTSYD (pronti contro termine inversi,
  miliardi di $, giornaliera), ECBASSETSW (attivo della BCE, milioni di €).
- Motore `engines/regime/cb_liquidity.py` (modello 1.1): tutto in miliardi; liquidita'
  netta della Fed = attivo - TGA - RRP; variazioni a 4, 13 e 52 settimane; stato
  "espansione" o "contrazione" dal segno della variazione a 13 settimane; storia
  settimanale con SPY accanto, tutta quella salvata (modello 1.0: 10 anni; vedi ADR 0136).
- API `GET /central-bank-liquidity`, scheda nella pagina Regimi.

## Conseguenze

- Descrittivo: nessuna regola di acquisto o vendita, il legame con i mercati cambia nel tempo.
- Le unita' delle serie FRED sono quelle pubblicate oggi; se FRED le cambiasse i livelli
  andrebbero ricontrollati.
