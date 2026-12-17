# ADR 0093 — Prova di ripristino mensile

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0007 (backup cifrati), ADR 0020 (controllo notturno e copia fuori disco)

## Contesto

I backup notturni vengono creati, cifrati e copiati, ma nessuno verifica che si possano
davvero ripristinare: un backup illeggibile si scopre solo il giorno in cui serve. La
checklist (N7) chiede una prova al mese.

## Decisione

- Nuovo lavoro notturno `restore_test`, dopo il backup: se l'ultima prova riuscita
  (calcolo `prova_ripristino`) ha meno di 28 giorni non fa nulla; altrimenti prende
  l'ultimo backup, crea il database di prova `iip_prova_ripristino` sullo stesso server,
  lo ripristina con gli stessi comandi standard (`gpg --decrypt | pg_restore`), conta le
  righe delle tabelle principali (prezzi, fatti, calcoli, schede, diario, ordini simulati,
  testi AI, avvisi) e cancella il database di prova.
- La prova non e' superata se il ripristino fallisce, se una tabella manca o se nel
  backup ci sono piu' righe che nel database di oggi (le tabelle sono di sola aggiunta),
  o se il database ha prezzi e il backup no. In quel caso il lavoro fallisce: il controllo
  di salute lo segnala su Telegram e la notte dopo si ritenta.
- Una prova riuscita salva il calcolo `prova_ripristino` con le righe contate.

## Conseguenze

- Una volta al mese il server ospita per qualche minuto una seconda copia del database:
  serve spazio libero pari a circa la dimensione del database.
- L'utente del database deve poter creare database (in Docker lo e' gia', e' il
  superutente creato dall'immagine).
