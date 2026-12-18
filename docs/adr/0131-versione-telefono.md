# ADR 0131 — Versione per telefono

Data: 2026-12-18 · Stato: accettata

## Contesto
Area G della checklist: usare la piattaforma dal telefono (per esempio la pagina Oggi o un
avviso Telegram che porta a un titolo). Le pagine erano pensate per uno schermo largo: menu su
una riga, tabelle piu' larghe dello schermo, campi stretti.

## Decisione
Solo foglio di stile, sotto i 760 pixel di larghezza:
- intestazione su piu' righe: marchio e pulsanti, poi la ricerca a tutta larghezza, poi il
  menu che scorre di lato;
- tabelle che scorrono orizzontalmente invece di allargare la pagina;
- griglie a una colonna, riquadri dei numeri a due colonne, campi dei moduli che si
  allargano; testo dei campi a 16 px perche' iPhone non ingrandisca la pagina.
- Verificato con Playwright (iPhone 13): nessuna pagina provata piu' larga dello schermo.

## Conseguenze
- Per sicurezza i servizi ascoltano solo sul PC (127.0.0.1): dal telefono la piattaforma non
  e' raggiungibile finche' non si sceglie un accesso (rete di casa o accesso remoto protetto).
  Questa scelta resta all'utente e non e' cambiata qui; il foglio di stile serve gia' anche
  per finestre strette sul PC e per quando l'accesso ci sara'.
- I grafici Plotly si adattano gia' alla larghezza.
