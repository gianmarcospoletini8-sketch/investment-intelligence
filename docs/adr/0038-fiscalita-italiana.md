# ADR 0038 — Fiscalita' italiana: zainetto, redditi di capitale e diversi, regimi

Stato: accettata (seconda delle "4 priorita'" della checklist, 12 dicembre 2026)

## Contesto

La piattaforma misurava i rendimenti prima delle imposte. Per un investitore italiano le
imposte cambiano le scelte: un ETF in guadagno paga sempre, una perdita su azioni puo'
azzerare l'imposta di un guadagno futuro, le minusvalenze scadono. Le regole vanno scritte
nel codice, con la loro versione, e ricontrollate quando cambia la legge.

## Decisione

- Motore puro `engines/tax/italy.py`, regole **IT-2026.1** (verificate a dicembre 2026 su
  guide aggiornate ai modelli 730/Redditi PF 2026; fonti normative TUIR artt. 44, 67, 68,
  D.Lgs. 461/1997, D.M. 13/12/2011):
  - 26%; titoli di Stato e white list 12,5% tramite il peso 48,08% del risultato;
  - guadagni di ETF e fondi armonizzati = **redditi di capitale**: imposta piena, zainetto
    non utilizzabile; perdite di ETF = **redditi diversi**: entrano nello zainetto;
  - azioni, obbligazioni, ETC/ETN, certificati = redditi diversi, compensabili;
  - zainetto: scade il 31/12 del quarto anno dopo il realizzo, si usano prima le
    minusvalenze piu' vecchie;
  - **amministrato**: imposta a ogni vendita in guadagno, nessuna restituzione per perdite
    successive; **dichiarativo**: saldo annuale (quadro RT), il saldo negativo va nello
    zainetto, quello positivo usa lo zainetto degli anni precedenti;
  - costo medio ponderato con commissioni, in euro al cambio del giorno;
  - bollo (o IVAFE con broker estero) 0,2% annuo pro rata, senza tetto per le persone
    fisiche;
  - ETF non armonizzati (non UCITS) solo segnalati, imposta non calcolata.
- Categoria fiscale di ogni strumento: campo `fiscale` della watchlist, altrimenti dedotta
  (emittente -> azione; ETF in euro -> UCITS; ETF in altre valute -> non armonizzato) e
  mostrata come "dedotta".
- Uso: pagina **Fiscale** con le imposte del portafoglio simulato (vendite, zainetto con
  scadenze, imposta se si vendesse oggi ogni posizione, bollo, rendimento dopo le imposte)
  e un **calcolatore** per operazioni scritte a mano (con zainetto iniziale). Il regime
  predefinito e lo zainetto gia' esistente stanno nel `.env` (`IIP_TAX_REGIME`,
  `IIP_TAX_CARRY_EUR={"2024": 350}`).
- API `GET /api/v1/tax/paper?regime=`, `POST /api/v1/tax/calculate`.

## Conseguenze

- E' una stima per decidere, non un calcolo da CAF: la pagina lo dice e mostra la versione
  delle regole.
- Nel simulato i dividendi sono dentro il prezzo (reinvestiti lordi), quindi finiscono nel
  guadagno tassato alla vendita: corretto per ETF ad accumulazione, approssimato per le
  azioni; il dividendo netto reale con le ritenute estere e' una voce successiva.
- Le voci successive della checklist riusano questo motore: imposte nel backtest,
  scadenzario delle minusvalenze, dividendo netto, quota white list degli ETF
  obbligazionari, regime dichiarativo con quadri RT/RW e IVAFE.
