# ADR 0087 — Avviso di scadenza della chiave AI

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0027 (avvisi Telegram), ADR 0056 (consumo AI)

## Contesto

La chiave API di Claude dell'utente ha una scadenza (8 gennaio 2027). Quando scade,
commenti, report e riassunti si fermano senza preavviso. La checklist (N7) chiede di
mostrare quanti giorni mancano, nella home e su Telegram.

## Decisione

- Nuova impostazione `IIP_AI_KEY_EXPIRES` (data AAAA-MM-GG, facoltativa): la piattaforma
  non puo' leggere la scadenza dalla chiave, va scritta nel file `.env` accanto alla
  chiave.
- `GET /api/v1/ai/status` restituisce `key_expires` e `key_days_left` (giorni a Roma). La
  home mostra la data nel riquadro dell'analista AI e, da 30 giorni prima, un riquadro in
  cima con i passi per rinnovarla.
- Nuovo avviso Telegram `chiave_ai`: uno per gradino, a 30, 14, 7, 3 e 1 giorno e il
  giorno della scadenza (chiave dell'avviso con data e gradino, quindi mai ripetuto).
- Senza chiave o senza data: nessun avviso.

## Conseguenze

- Dopo il rinnovo basta cambiare la data: gli avvisi ripartono per la nuova scadenza.
- Nessuna migrazione.
