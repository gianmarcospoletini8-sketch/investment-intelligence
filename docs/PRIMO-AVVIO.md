# Primo avvio sul computer personale

Tempo stimato: 30-45 minuti. Alla fine la piattaforma gira in Docker, si aggiorna ogni sera
alle 23:00 e fa un backup cifrato. Se il computer e' spento, al riavvio recupera i giorni persi.

## 1. Programmi

- **Docker Desktop** (Windows o Mac): https://www.docker.com/products/docker-desktop/
  Nelle impostazioni attiva "Start Docker Desktop when you sign in", cosi' gli aggiornamenti
  partono con il computer.
- **Git** (facoltativo): in alternativa scarica lo ZIP del repository da GitHub.

## 2. Codice

```bash
git clone https://github.com/gianmarcospoletini8-sketch/investment-intelligence.git
cd investment-intelligence
```

## 3. Chiavi gratuite

| Fonte | Dove | Variabile in `.env` |
| --- | --- | --- |
| SEC | nessuna chiave: basta nome ed email | `IIP_SEC_USER_AGENT="Nome Cognome tua@email"` |
| FRED | https://fred.stlouisfed.org/docs/api/api_key.html | `IIP_FRED_API_KEY` |
| Tiingo | registrazione su https://www.tiingo.com, poi pagina API | `IIP_TIINGO_TOKEN` |
| EODHD | registrazione su https://eodhd.com, poi "API Token" nel profilo (gratuito: 20 richieste al giorno, 1 anno di storico; conferma i prezzi europei di Yahoo) | `IIP_EODHD_API_KEY` |
| Finnhub | registrazione su https://finnhub.io, poi "API Key" nella dashboard (gratuito: notizie dei titoli USA, circa 1 anno di storico, 60 richieste al minuto) | `IIP_FINNHUB_API_KEY` |
| Stooq | oggi non disponibile per i programmi (controllo anti-robot): lasciare vuoto | `IIP_STOOQ_API_KEY` |

BCE, ESMA, filings.xbrl.org e Yahoo non richiedono chiavi.

## 4. Configurazione

```bash
cp .env.example .env          # su Windows PowerShell: copy .env.example .env
```

Apri `.env` e completa: password del database (in due punti: `POSTGRES_PASSWORD` e dentro
`IIP_DATABASE_URL`), User-Agent SEC e chiavi.

Crea la passphrase dei backup: un file `secrets/backup_passphrase` con una frase lunga
(almeno 5-6 parole a caso). **Salvane una copia in un gestore di password**: senza, i backup
non si possono aprire.

Facoltativo: modifica `config/watchlist.json` con i titoli e le serie che vuoi seguire.

## 5. Avvio

```bash
docker compose build
docker compose up -d db
docker compose run --rm api alembic upgrade head
```

## 6. Verifica delle fonti

```bash
docker compose run --rm worker iip check-sources
```

Ogni riga dice `OK` o `ERR` per una fonte, oppure `--` per una fonte disattivata di proposito.
Se qualche riga dice `ERR`, **copia l'output e incollalo nella chat del progetto**.

Stooq risulta `--`: dal 2026 risponde ai programmi con un controllo anti-robot pensato per i
browser, e quel controllo non va aggirato. I prezzi arrivano da Yahoo e Tiingo; per i titoli
europei, senza Stooq, resta solo Yahoo e non c'e' una seconda fonte di confronto.

## 7. Avvio definitivo

```bash
docker compose up -d
docker compose logs -f worker     # Ctrl+C per uscire dai log
```

Il worker esegue subito i job dovuti e poi aspetta le 23:00. Nei log trovi, per ogni job, i
giorni eseguiti, quelli falliti (ritentati la volta dopo) e quelli non recuperabili.

## 8. Interfaccia web

Con `docker compose up -d` parte anche l'interfaccia. Apri nel browser:

**http://localhost:3000**

Trovi i titoli della watchlist; per ognuno il grafico dei prezzi, bilanci e indici, la
valutazione (pulsante "Calcola la valutazione"), i multipli e l'analista AI. E' visibile
solo dal tuo computer.

L'analista AI e' facoltativo e a pagamento a consumo: per accenderlo segui
[`ANALISTA-AI.md`](ANALISTA-AI.md).

### Aggiornare a una nuova versione

Il modo piu' semplice: **doppio clic su `aggiorna.bat`** nella cartella del progetto. Scarica
la versione nuova, ricostruisce i programmi, aggiorna le tabelle del database (i dati
restano), riavvia tutto e mostra il controllo di salute. Se qualcosa va storto si ferma e
lo dice.

In alternativa, dal Prompt dei comandi nella cartella del progetto:

```bash
git pull
docker compose build
docker compose run --rm api alembic upgrade head
docker compose up -d
```

Il terzo comando aggiorna le tabelle del database senza toccare i dati gia' salvati.

## 9. Funzionamento in autonomia

Con `docker compose up -d` il servizio `worker` resta acceso: aggiorna i dati appena parte
(recuperando i giorni in cui il computer era spento) e poi ogni sera alle 23:00, backup
compreso. Perche' lavori da solo servono due cose:

1. In Docker Desktop, **Settings > General**: spunta "Start Docker Desktop when you sign in
   to your computer". Cosi' tutto riparte da solo quando accendi il computer.
2. Controlla che il worker sia acceso: `docker compose ps` deve mostrare `worker` con stato
   `running` (o `Up`).

Dopo ogni aggiornamento il worker fa un **controllo di salute**: dice se ogni aggiornamento
e' riuscito, se qualcuno e' fermo o fallito, se l'ultimo backup e' recente e se ci sono
prezzi smentiti da una seconda fonte. Per vederlo subito:

```bash
docker compose run --rm worker iip salute
```

### Avvisi su Telegram (facoltativo, gratuito)

Per ricevere il controllo di salute sul telefono ogni sera:

1. Su Telegram cerca **@BotFather**, scrivi `/newbot`, scegli un nome (es. "Investment
   Intelligence di Gianmarco") e un nome utente che finisce con `bot`. BotFather risponde con
   un **token** (una riga tipo `123456:ABC-...`). Non condividerlo con nessuno.
2. Nel file `.env` aggiungi `IIP_TELEGRAM_BOT_TOKEN=` seguito dal token.
3. Apri il tuo bot su Telegram (il link te lo da' BotFather) e scrivigli `ciao`.
4. Dal Prompt dei comandi: `docker compose run --rm worker iip telegram-chat-id`. Copia la
   riga `IIP_TELEGRAM_CHAT_ID=...` che compare nel file `.env`.
5. Riavvia il worker e prova l'invio:

```bash
docker compose up -d
docker compose run --rm worker iip salute --invia
```

Da quel momento arriva un messaggio dopo ogni aggiornamento. Se preferisci riceverlo solo
quando qualcosa non va, metti `IIP_NOTIFY_MODE=problemi` nel `.env`. Se una sera non arriva
nessun messaggio, il computer era spento o il worker e' fermo.

## 10. Backup

I backup cifrati finiscono nella cartella `backups/` del progetto: gli ultimi 14 giorni piu'
il primo di ogni mese per 12 mesi. Copia periodicamente quella cartella su un disco esterno
o su un servizio cloud: un backup sullo stesso disco non protegge da un guasto del disco.

### Copia automatica fuori dal disco

Il worker puo' copiare ogni backup, subito dopo averlo creato, in una seconda cartella (per
esempio una cartella di OneDrive, che finisce nel cloud). I file sono gia' cifrati: senza la
passphrase nessuno puo' leggerli.

1. Crea la cartella, ad esempio `C:\Users\<tuo-nome>\OneDrive\Backup-IIP`.
2. Nel file `.env` aggiungi la riga `IIP_BACKUP_COPIA=` seguita dal percorso, ad esempio
   `IIP_BACKUP_COPIA=C:\Users\<tuo-nome>\OneDrive\Backup-IIP`.
3. Doppio clic su `aggiorna.bat` (oppure `docker compose up -d`).
4. Prova: `docker compose run --rm worker iip run-jobs --forza`, poi controlla che nella
   cartella compaia un file `iip-....dump.gpg`.

Nella copia vale la stessa rotazione (14 giorni + 12 mensili). Se la copia non riesce, il
controllo di salute lo segnala e la sera dopo si ritenta. Conserva la passphrase
(`secrets/backup_passphrase`) anche in un posto diverso dalla cartella dei backup, per
esempio un gestore di password.

Se la cartella del progetto e' sincronizzata (OneDrive, Dropbox...) e preferisci tenere i
backup fuori da li', crea accanto a `docker-compose.yml` un file
`docker-compose.override.yml` che li sposta in un volume Docker:

```yaml
services:
  worker:
    volumes:
      - backups:/backups
volumes:
  backups:
```

In questo caso per copiarli altrove: `docker compose cp worker:/backups ./copia-backup`
(con il worker avviato).

Ripristino:

```bash
docker compose run --rm worker iip restore /backups/<nome-file>
```

## Comandi utili

| Comando | Cosa fa |
| --- | --- |
| `docker compose run --rm worker iip run-jobs` | esegue subito i job dovuti |
| `docker compose run --rm worker iip run-jobs --forza` | li esegue anche se oggi sono gia' andati (es. dopo un aggiornamento) |
| `docker compose run --rm worker iip backup` | backup immediato |
| `docker compose run --rm worker iip salute` | controllo di salute degli aggiornamenti automatici (aggiungere `--invia` per riceverlo anche su Telegram) |
| `docker compose run --rm worker iip fondamentali CIK0000320193` | bilanci normalizzati e indici in JSON (aggiungere `--as-of AAAA-MM-GG` per vedere solo cio' che era noto a quella data) |
| `docker compose run --rm worker iip valuta AAPL` | valutazione DCF Bear/Base/Bull con i dati salvati (servono bilanci, prezzi del titolo e dell'indice, tasso privo di rischio); il risultato resta registrato nel database |
| `docker compose run --rm worker iip multipli AAPL --peers MSFT,GOOGL,META` | multipli del titolo e dei concorrenti (ognuno con `subject` nella watchlist) e valori impliciti |
| `docker compose run --rm worker iip serie AAPL` | rendimenti totali calcolati da prezzi, split e dividendi, buchi nei dati, qualita' della serie, capitalizzazione e ultimi dodici mesi (aggiungere `--eur` per il rendimento in euro, `--as-of AAAA-MM-GG` per vedere solo cio' che era noto a quella data) |
| `docker compose run --rm worker iip tecnica AAPL` | ultimi valori di RSI, MACD, medie mobili, Bande di Bollinger, ATR, ADX e altri, con lo stato (stabile o in assestamento); il grafico completo e' nella pagina del titolo |
| `docker compose run --rm worker iip statistiche AAPL` | rendimento, volatilita', Sharpe, Sortino e massimo calo con il loro intervallo di confidenza; esposizione ai fattori Fama-French |
| `docker compose run --rm worker iip fattori` | punteggi di valore, qualita', momentum, bassa volatilita' e crescita dei titoli della watchlist (aggiungere `"sector"` ai titoli per confrontarli nel loro settore) |
| `docker compose run --rm worker iip backtest /app/config/backtest_esempio.json` | prova una strategia sul passato con i soli dati noti a ogni data, costi e imposte; i risultati sono anche nella pagina "Backtest" (http://localhost:3000/backtest). Aggiungere `--apri-cassaforte` solo per la prova finale, una volta, a strategia decisa. Per i titoli europei aggiungere `"isin"` nella watchlist (imposte sulle transazioni e date di quotazione) |
| `docker compose run --rm worker iip screener /app/config/screener_esempio.json` | filtra i titoli della watchlist con regole scritte (con unita', es. `"mld EUR"`, `"%"`); per ogni titolo dice se passa, perche' non passa o quale dato manca. Anche nella pagina "Screener" (http://localhost:3000/screener). Per lo sconto sul DCF serve aver eseguito prima `iip valuta` |
| `docker compose run --rm worker iip portafoglio /app/config/portafoglio_esempio.json` | ricostruisce giorno per giorno un portafoglio modello in euro (pesi o quantita', ribilanciamento a soglia, costi e imposte, dividendi): valore, posizioni, esposizioni e confronto con il benchmark; anche nella pagina Portafogli |
| `docker compose run --rm worker iip sotp /app/config/sotp_esempio.json` | somma delle parti da un file di segmenti (copiare e adattare l'esempio) |
| `docker compose down` | ferma tutto (i dati restano) |
| http://127.0.0.1:8000/docs | API locale |

La prima volta prezzi, cambi e tassi BCE vengono scaricati per gli ultimi 10 anni
(`IIP_HISTORY_YEARS` nel file `.env`); dopo, ogni sera, solo i giorni nuovi. Se il file
`.env` e' stato creato prima della Fase 4 e contiene `IIP_HISTORY_YEARS=5`, cambiarlo in
`IIP_HISTORY_YEARS=10` e lanciare `docker compose run --rm worker iip run-jobs --forza`:
lo storico mancante viene scaricato una volta sola (servono 10 anni per gli stress test
sul 2020 e, dove le fonti lo permettono, piu' indietro).
