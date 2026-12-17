# ADR 0086 — Revisione della quarantena

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0001 (dati di sola aggiunta), ADR 0020 (controllo notturno)

## Contesto

I controlli automatici mettono in quarantena i dati sospetti invece di scartarli in
silenzio. Dopo gli scaricamenti storici le righe aperte sono migliaia (oltre 4.600) e non
c'era un modo di decidere. La checklist (N7) chiede una pagina per accettare o scartare
in blocco.

## Decisione

- Gruppo = stessa fonte e stesso tipo di motivo (il testo del motivo con i numeri
  sostituiti da `#`, `engines/quarantine.py`). La pagina `/quarantena` mostra per ogni
  gruppo righe, dati diversi, periodo e 5 esempi.
- "Scarta il gruppo": `resolved_at` e `resolution = 'scartato a mano'` su tutte le righe
  aperte del gruppo. E' l'unico cambiamento ammesso sulla tabella `quarantine` (che non
  ha il vincolo di sola aggiunta proprio per questo).
- "Accetta e salva i prezzi": solo per i prezzi giornalieri (una barra, o la barra della
  fonte principale quando due fonti non erano d'accordo). Le barre vengono salvate come
  prezzi da una sola fonte (`single_source`) e le righe segnate `accettato a mano`. Per
  gli altri dati (bilanci, serie macro, notizie) si puo' solo scartare: il formato del
  dato originale non e' sempre ricostruibile senza errori.
- Le fonti scaricate per intero ripropongono ogni notte gli stessi valori: una riga con
  stessa fonte, entita' e motivo di una gia' decisa non torna nell'elenco (e gia' oggi
  non conta come nuova nel controllo notturno).
- API `GET /api/v1/quarantine` e `POST /api/v1/quarantine/resolve {chiave, azione}`.

## Conseguenze

- Nessuna migrazione. Una decisione presa non si annulla dalla pagina.
- Un prezzo accettato a mano resta distinguibile solo dalla quarantena (stesso stato dei
  prezzi da una sola fonte): e' voluto, perche' i calcoli lo trattano allo stesso modo.
