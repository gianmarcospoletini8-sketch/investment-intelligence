# ADR 0020: controllo di salute e avvisi su Telegram

- Stato: accettata (8 dicembre 2026)

## Contesto
La piattaforma si aggiorna da sola ogni sera (ADR 0006), ma un job fermo o un backup che
non parte si scoprono solo leggendo i log di Docker. L'utente non e' uno sviluppatore e vuole
che la piattaforma lavori in autonomia, senza spese.

## Decisione
- Dopo ogni esecuzione dei job (all'avvio del computer e alle 23:00) il worker esegue un
  **controllo di salute** (`iip.jobs.health`, logica pura e testata):
  - problema se un job attivo non e' mai andato a buon fine, se la sua ultima esecuzione e'
    fallita, o se l'ultimo giorno riuscito e' piu' vecchio dell'ultimo giorno lavorativo
    (dell'ultimo giorno per i job di tutti i giorni, come il backup);
  - problema se manca un backup cifrato degli ultimi 2 giorni;
  - avviso (non problema) per i prezzi smentiti da una seconda fonte e per i dati finiti in
    quarantena nelle ultime 26 ore: vanno guardati da una persona;
  - i job non attivabili (chiave o file mancante) sono elencati a parte: sono una scelta
    nota, non un guasto, e nel messaggio serale compaiono solo se c'e' un problema.
- Il messaggio va sempre nel log e, se configurato, su un **bot Telegram personale**
  (gratuito; token e chat solo nel `.env`). `IIP_NOTIFY_MODE=problemi` lo invia solo quando
  qualcosa non va. Se nessun messaggio arriva per un giorno, il worker e' fermo: anche
  l'assenza e' un segnale.
- L'invio sta in `iip.dal.notify`: il DAL resta l'unico punto che usa la rete. Un invio
  fallito non ferma mai gli aggiornamenti, e il token non compare nei messaggi di errore.
- Comandi: `iip salute [--invia]` (subito), `iip telegram-chat-id` (configurazione).
- `aggiorna.bat` nella cartella del progetto esegue con un doppio clic pull, build,
  migrazioni, riavvio e controllo di salute.

## Aggiunta: copia dei backup fuori dal disco
- `IIP_BACKUP_COPIA` nel `.env` (cartella del computer, es. OneDrive) viene montata nel
  worker come `/backups-copia`; dopo ogni backup il file cifrato viene copiato li' (prima in
  un file `.part`, poi rinominato) con la stessa rotazione. Una copia non riuscita fa
  risultare fallito il job di backup, cosi' il controllo di salute la segnala; il controllo
  verifica anche che la copia piu' recente abbia al massimo 2 giorni.

## Correzioni dopo la prima prova reale (8 dicembre 2026)
- Un'esecuzione fallita non e' un problema se per quel giorno esiste gia' un'esecuzione
  riuscita (es. curva BCE scaricata al mattino, 503 su un aggiornamento forzato del
  pomeriggio): il dato c'e'.
- Quarantena: si contano solo le coppie entita'/motivo mai segnalate prima della finestra,
  divise per fonte. Le fonti scaricate per intero a ogni esecuzione rimettono in quarantena
  gli stessi valori ogni giorno, che non sono una novita'.

## Alternative scartate
- Email: serve un server SMTP con password; su Gmail una "password per le app". Telegram
  e' gratuito, senza password e arriva sul telefono.
- Servizi di notifica pubblici senza account (es. ntfy.sh con argomento pubblico): chiunque
  conosca il nome dell'argomento legge i messaggi.
- Aggiornamento automatico del codice (`git pull` notturno): un cambiamento non verificato
  partirebbe senza che l'utente lo sappia; l'aggiornamento resta un gesto esplicito.

## Conseguenze
Un guasto si vede entro la sera stessa sul telefono. Il controllo non verifica la
correttezza dei valori (lo fanno validazione, riconciliazione e quarantena), solo che la
catena di aggiornamento lavori.
