# ADR 0006: job notturni con recupero e backup cifrati

- Stato: accettata (6 dicembre 2026)

## Contesto
La piattaforma gira sul computer personale, che non e' sempre acceso. Le fonti gratuite
possono essere irraggiungibili per qualche giorno.

## Decisione
- Un servizio `worker` in Docker esegue i job all'avvio e poi ogni sera alle 23:00 ora italiana.
- Ogni esecuzione e' registrata in `job_run`. Ogni job dichiara come si recupera un giorno
  perso: `per_day` (si richiede il giorno passato, fino a 30 giorni lavorativi), `latest`
  (ogni esecuzione scarica tutto lo storico) o `snapshot` (la fonte mostra solo oggi: i giorni
  persi sono registrati come `unrecoverable`, mai ricostruiti a posteriori).
- Un errore ferma il recupero di quel job, non degli altri; i giorni restanti si ritentano.
- Per i prezzi si scaricano tutte le fonti indicate: la primaria viene validata e riconciliata
  con la seconda, le altre sono salvate come archivio (`unchecked`).
- Backup giornaliero con `pg_dump` cifrato con GnuPG (AES-256, passphrase in un file
  segreto di Docker), rotazione 14 giorni + 12 mensili. Strumenti standard, ripristinabili
  anche senza la piattaforma.

## Conseguenze
I giorni persi sono sempre visibili. La sicurezza dei backup dipende dalla copia esterna
della cartella `backups/` e dalla conservazione della passphrase fuori dal computer.
