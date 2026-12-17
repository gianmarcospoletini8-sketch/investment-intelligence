# ADR 0067 — Campanelli d'allarme nei depositi SEC

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0035 (notizie e comunicati SEC), ADR 0027 (avvisi Telegram)

## Contesto

La checklist (N4) chiede di segnalare i depositi che spesso precedono guai contabili:
bilancio in ritardo (NT 10-K), cambio del revisore, bilanci precedenti non piu' affidabili.
Gli 8-K sono gia' salvati con i loro item ufficiali; gli avvisi di ritardo no.

## Decisione

- L'adattatore `sec_filings` salva anche gli avvisi NT 10-K, NT 10-Q, NT 20-F (e rettifiche)
  come comunicati ufficiali, argomento "Contabilita' e revisione".
- Motore puro `engines/news/red_flags.py` (modello 1.0) con regole fisse:
  - gravi: NT 10-K / NT 20-F, item 4.02 (bilanci non piu' affidabili), 3.01 (avviso di
    delisting), 1.03 (fallimento), 2.04 (debito accelerato);
  - attenzione: NT 10-Q, 4.01 (cambio revisore), 2.06 (svalutazione rilevante),
    1.05 (incidente informatico).
  - Lo stesso codice entro 30 giorni conta una volta (rettifiche /A).
  - Livello: rosso con un campanello grave negli ultimi 3 anni; giallo con uno di attenzione
    negli ultimi 3 anni o uno grave piu' vecchio; altrimenti verde.
- Vista "as of" sugli ultimi 10 anni: `GET /instruments/{id}/red-flags`, scheda nella pagina
  del titolo con il collegamento a ogni deposito.
- Avviso Telegram `campanello` per ogni campanello depositato negli ultimi 14 giorni, una
  volta per deposito.

## Conseguenze

- Nessun costo e nessuna AI: solo codici ufficiali.
- Gli avvisi NT gia' passati entrano nel database solo rileggendo lo storico una volta
  (`iip notizie --storico --anni 20`); i nuovi arrivano con il lavoro notturno.
- Le societa' europee senza depositi SEC restano "non valutabili".
