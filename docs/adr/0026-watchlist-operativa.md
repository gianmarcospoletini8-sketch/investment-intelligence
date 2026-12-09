# ADR 0026: watchlist operativa, dimensione della posizione e checklist prima di comprare

- Stato: accettata (9 dicembre 2026), Fase 5.2
- Dal progetto della Fase 5 "Decidere meglio" (approvato il 9 dicembre 2026 con le scelte
  predefinite): prezzo di ingresso tuo o calcolato, quanto comprare, checklist anti-errore.

## Contesto
La scheda decisionale (ADR 0025) dice a che prezzo un titolo diventa interessante, ma
non quanto comprarne ne' se la decisione e' stata pensata. Gli errori tipici di chi
investe da solo sono posizioni troppo grandi su titoli volatili, acquisti fatti per
fretta e nessuna idea di quando vendere. Il portafoglio reale non si importa (decisione
del 6 dicembre) e il portafoglio simulato arriva con la 5.4.

## Decisione
- **Prezzo di ingresso tuo**: tabella `entry_target` (migrazione 0007), solo aggiunta;
  vale l'ultima riga del titolo, prezzo NULL = tolto. E' nella valuta di quotazione.
  La watchlist operativa mostra entrambi i prezzi; quello che vale e' il tuo se c'e'.
  La scheda decisionale non cambia: zona e giudizio restano calcolati.
- **Dimensione** (motore puro `engines/decision/operational.py`): peso = rischio
  accettato / perdita plausibile. Perdita plausibile = calo peggiore su 12 mesi nella
  storia disponibile (gia' nella scheda), mai sotto il 25%; senza un anno di storia, 50%.
  Tetti 10% per titolo e 30% per settore contando quanto hai gia'. Capitale 10.000 EUR,
  rischio 2%: tutto in `.env` (`IIP_DECISION_CAPITAL_EUR`, `IIP_DECISION_RISK_PER_POSITION`,
  `IIP_DECISION_MAX_STOCK`, `IIP_DECISION_MAX_SECTOR`). Azioni intere con il cambio BCE.
- **Checklist**: 8-9 controlli automatici sulla scheda (valutabile; prezzo entro
  l'ingresso, attenzione se tra ingresso e Base; qualita' almeno media; confidenza almeno
  media; prezzo di al massimo 7 giorni; importo entro il suggerito, attenzione fino a
  1,5 volte; tetti per titolo e settore; calo oltre il 30% in 12 mesi = attenzione) e 6
  risposte tue (tesi, condizione di uscita, capisco l'azienda, reggo il calo plausibile,
  nessuna fretta, ho letto la tesi contraria). Esito pronto / con riserve / non pronto.
  Ogni stato ha simbolo e testo, non solo colore.
- **Salvataggio**: la checklist si prova quante volte si vuole; "Salva" la registra in
  `buy_check` (solo aggiunta) con l'id della scheda usata. Sara' l'aggancio del diario
  (5.4).
- **Finche' non c'e' il portafoglio simulato**, quanto hai gia' nel titolo e nel settore
  lo scrivi tu nella checklist (0 di default); la tabella operativa assume 0.
- **Dove**: API `GET /api/v1/operational`, `PUT /instruments/{id}/entry-price`,
  `POST /instruments/{id}/buy-check`, `GET /instruments/{id}/buy-checks`; comandi
  `iip operativa` e `iip ingresso TITOLO PREZZO | --togli`; pagina "Operativa" e sezione
  "Prima di comprare" nella pagina del titolo.

## Conseguenze
- Nessun ricalcolo pesante: la watchlist operativa legge l'ultima scheda salvata.
- Il calo peggiore su 12 mesi dipende dalla storia scaricata (10 anni di default): per un
  titolo quotato da poco la dimensione e' prudente (50%).
- La checklist non dice di comprare: controlla che la decisione rispetti regole scelte da te.
