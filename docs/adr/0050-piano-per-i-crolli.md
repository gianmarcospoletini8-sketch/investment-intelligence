# ADR 0050 — Piano per i crolli

Stato: accettata (checklist N3 "Piano per i crolli", 12 dicembre 2026)

## Contesto

Nei crolli si decide peggio: si vende per paura o si resta fermi. Un piano scritto prima,
a mente fredda, e ricordato nel momento giusto aiuta a seguirlo.

## Decisione

- Il piano: per ogni soglia di calo (proposte -20%, -30%, -40%) un testo libero; indice di
  riferimento a scelta tra gli strumenti della watchlist (predefinito VWRL, FTSE
  All-World). Salvato in `config/piano_crolli.json`, fuori da git, scritto dalla pagina
  Regimi (API `GET`/`PUT /api/v1/crash-plan`) con la data in cui e' stato scritto.
- Calo = ultimo livello a rendimento totale / massimo degli ultimi 12 mesi - 1.
- Avviso Telegram (tipo `crollo`) quando il calo supera una soglia: ripete il testo scritto.
  Una volta per soglia e per massimo di partenza; dopo un nuovo massimo, un nuovo calo
  avvisa di nuovo.

## Conseguenze

- La piattaforma non giudica il piano: lo ricorda. Il diario delle decisioni resta il posto
  dove annotare cosa si e' fatto davvero.
