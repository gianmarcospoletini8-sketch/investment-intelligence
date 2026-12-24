# Analista AI: come si accende e quanto costa

L'analista AI legge una valutazione gia' calcolata dalla piattaforma e la spiega a parole:
punti di forza e deboli, scenari, rischi, cosa tenere d'occhio e un livello di confidenza.
Non calcola nulla e non inventa numeri: ogni cifra che scrive viene controllata contro i
dati salvati, e le frasi che non superano il controllo vengono tolte (ADR 0010).

> E' uno strumento di ricerca, non consulenza finanziaria: non da' consigli di acquisto
> o vendita e non indica prezzi obiettivo.

## Costo

L'API di Claude e' **a pagamento a consumo** ed e' separata dall'abbonamento a Claude.ai.
Con le impostazioni predefinite (modello Claude Opus 5.5, sforzo medio) un'analisi costa
in genere **pochi centesimi di dollaro** (circa 0,05-0,15 $); il caso peggiore, con il
secondo tentativo, e' intorno a 0,70 $. La spesa di ogni analisi e' registrata e
visibile nell'interfaccia.

Ci sono due protezioni, e conviene usarle entrambe:
1. **Limite della piattaforma**: `IIP_AI_MONTHLY_BUDGET_USD` nel file `.env`
   (predefinito 5 dollari al mese). Oltre il limite l'analisi non parte.
2. **Limite nella console di Anthropic**: e' quello definitivo, lo applica Anthropic.

## Accenderlo (Windows, una volta sola)

1. Apri [platform.claude.com](https://platform.claude.com), accedi o crea un account.
2. In **Billing** aggiungi un credito (ad esempio 5 o 10 dollari): con il credito
   prepagato non puoi spendere di piu'.
3. In **Settings > Limits** imposta un limite di spesa mensile (ad esempio 10 dollari).
4. In **API Keys** premi **Create Key**, dai un nome (es. "investment-intelligence")
   e copia la chiave, che inizia con `sk-ant-`. Viene mostrata una sola volta.
5. Nella cartella del progetto apri il file `.env` con il Blocco note e completa la riga:
   ```
   IIP_ANTHROPIC_API_KEY=sk-ant-...la-tua-chiave...
   IIP_AI_KEY_EXPIRES=2027-01-08
   ```
   La seconda riga e' la data di scadenza della chiave, se la Console ne mostra una: da 30
   giorni prima la home e Telegram ti avvisano (ADR 0087). Salva. **Non incollare mai la chiave in chat, email o nel repository.**
6. Nel Prompt dei comandi, dalla cartella del progetto:
   ```
   docker compose up -d --build
   ```

Per spegnerlo basta svuotare la riga della chiave e ripetere il passo 6.

## AI per le decisioni (Fase 5.5)

Con la stessa chiave si accendono anche:
- **Commento alla scheda** (sezione "Commento AI e avvocato del diavolo" nella pagina del
  titolo): Sonnet 5.5 spiega la scheda in poche frasi. Ogni venerdi' notte i titoli con la
  scheda cambiata vengono commentati in blocco, a meta' prezzo, ogni due settimane
  (`IIP_AI_COMMENT_EVERY_DAYS=14`, decisione del 12 dicembre 2026). Se i dati non sono cambiati
  il commento precedente viene riusato senza spendere nulla.
- **Avvocato del diavolo**: il caso contro il giudizio della scheda e un pre-mortem. Con
  "approfondito" lo scrive Opus 5.5 (circa 0,20 $).
- **Prova AI** (menu a sinistra, gruppo Sistema): fai scrivere a Haiku, Sonnet e Opus il commento degli stessi
  10 titoli, dai un voto senza sapere chi ha scritto cosa e guarda costi e frasi scartate.
  Costa una volta circa 1-3 $.

Il limite di spesa della piattaforma e' 16 $ al mese (`IIP_AI_MONTHLY_BUDGET_USD`). Le chiavi
nuove della Console possono avere una scadenza: quando scade, crea una nuova chiave,
sostituiscila nel `.env` e lancia `aggiorna.bat`.

## Report settimanale (Fase 5.6)

Ogni venerdi' sera, dopo l'aggiornamento, la piattaforma calcola cosa e' cambiato nella
settimana (movimenti, schede decisionali, titoli in zona di acquisto, avvisi, portafoglio
simulato, decisioni da rivedere) e Sonnet 5.5 scrive un breve commento in blocco (circa
0,01 $ a settimana). Il sabato mattina dalle 8 il riassunto arriva su Telegram; il report
completo e' nella pagina **Report**. Senza chiave arriva lo stesso, con i soli numeri.

- Per vederlo subito: pagina Report, pulsante "Rifai il report della settimana chiusa"
  (non manda niente su Telegram), oppure da PowerShell nella cartella del progetto:
  `docker compose run --rm worker iip report-settimanale --invia`.
- Per spegnerlo: `IIP_WEEKLY_REPORT_ENABLED=false` nel `.env`, poi `aggiorna.bat`.
