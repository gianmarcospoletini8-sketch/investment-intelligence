# ADR 0132 — Modalita' didattica

Data: 2026-12-18 · Stato: accettata

## Contesto
Area G della checklist: spiegare i termini tecnici (ROIC, WACC, duration, valore p...) a chi
non e' del mestiere, senza riempire ogni pagina di note.

## Decisione
- Glossario in `lib/glossary.ts`: 39 termini con spiegazione breve in italiano e le forme con
  cui compaiono nelle pagine; parole corte (PAC, RSI, TER) riconosciute solo come parola
  intera.
- Pulsante "Didattica" nell'intestazione: accende un pannello fisso con i soli termini
  presenti nel testo della pagina aperta (letto dopo il caricamento dei dati e con il
  pulsante Aggiorna). La scelta resta nel browser.
- Nessuna modifica alle pagine e nessuna AI: testi scritti una volta, gratuiti e stabili.
- Corretto anche l'intestazione su schermo largo: il menu ora va a capo invece di spingere
  fuori schermo i pulsanti a destra.

## Conseguenze
- Le spiegazioni sono generali: i numeri restano quelli della pagina.
- Solo in italiano per ora (come le pagine non ancora tradotte).
