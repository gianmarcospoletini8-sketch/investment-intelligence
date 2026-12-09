# ADR 0028: diario delle decisioni e portafoglio simulato

- Stato: accettata (9 dicembre 2026), Fase 5.4
- Dal progetto della Fase 5 "Decidere meglio" (approvato il 9 dicembre 2026 con le scelte
  predefinite): diario con revisioni a 3, 6 e 12 mesi, anche per le decisioni di non
  comprare; portafoglio simulato in avanti da 10.000 EUR.

## Contesto
Una scheda dice cosa pensa il modello oggi; non dice se le nostre decisioni, nel tempo,
sono state buone. Per saperlo servono due cose scritte prima di conoscere l'esito: cosa si
e' deciso e perche' (diario), e un portafoglio che esegue davvero quelle decisioni con
costi realistici (simulato). Entrambi non si possono riscrivere a posteriori.

## Decisione
- **Motore puro** `engines/paper`: `ledger.py` (registro degli ordini, posizioni, valore,
  VaR) e `journal.py` (scadenze ed esito delle revisioni). Composizione in
  `analysis/paper.py`.
- **Ordini simulati** (`paper_order`, migrazione 0009, solo aggiunta): un ordine scritto
  il giorno D (ora di Roma) si esegue all'apertura della prima seduta dopo D, mai a un
  prezzo gia' noto. Costi del backtest (ADR 0016): commissione 0,10% con minimo 2,50 EUR,
  mezzo spread per liquidita', imposta sulle transazioni IT/FR/ES con le aliquote
  dell'anno. Un acquisto senza liquidita' sufficiente non si esegue e lo si dice.
  Annullare e' possibile solo prima dell'esecuzione, con un nuovo ordine "annulla".
- **Posizioni in livelli di rendimento totale**: frazionamenti e dividendi (reinvestiti)
  sono inclusi senza eventi a parte. Valori in EUR con i cambi BCE del giorno.
- **Confronto**: benchmark 60% SPY + 40% EXSA comprato con lo stesso capitale alla prima
  seduta dopo il primo ordine.
- **Rischio**: VaR storico 97,5% a 1 giorno con i pesi di oggi sugli ultimi 504 giorni;
  avviso notturno (ADR 0027) se supera `IIP_ALERT_VAR_THRESHOLD` (2%).
- **Diario** (`journal_entry`, solo aggiunta): decisione (compro, non compro, aspetto,
  vendo) con tesi, condizione di uscita, prezzo e scheda del giorno, checklist e ordine
  simulato collegati; revisioni a 3/6/12 mesi con il rendimento totale del titolo contro il
  benchmark nello stesso periodo; correzioni come nuove righe, mai modifiche.
- **Esito**: a favore se il titolo batte il benchmark di oltre 2 punti dopo "compro", o
  fa peggio di oltre 2 punti dopo "non compro", "aspetto" o "vendo"; neutra entro 2 punti.
  Una revisione scaduta genera un avviso notturno.
- **Dimensione** (ADR 0026): la checklist usa le posizioni del simulato quando non le
  scrivi a mano.
- API `/api/v1/paper`, `/paper/orders`, `/journal`, `/journal/{id}/review`,
  `/journal/{id}/correction`; comandi `iip simulato` e `iip diario`; pagine Simulato e
  Diario.

## Conseguenze
- Il simulato parte da oggi: non ha storia e non si puo' confrontare con il passato.
- Una decisione giudicata "a favore" a 3 mesi non e' una prova: il campione e' piccolo e
  il rumore grande. Il diario serve a vedere schemi ripetuti, non singoli esiti.
- Il portafoglio reale resta fuori (scelta del 6 dicembre 2026).
