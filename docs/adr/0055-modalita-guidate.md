# ADR 0055 — Modalita' guidate: le cinque domande e cosa fare questo mese

Stato: accettata (thread "Creare strategie guidate per battere i professionisti",
17 dicembre 2026; scelta predefinita Nucleo + satellite approvata dall'utente)

## Contesto

La piattaforma ha molti strumenti (schede decisionali, taratura, strategie, ETF europei,
tasse, obiettivi), ma chi la apre deve sapere da solo come combinarli. L'obiettivo e' battere
i gestori professionali. I dati S&P SPIVA a fine 2025 dicono che in 10 anni l'85,6% dei fondi
USA di grandi aziende ha fatto peggio dell'S&P 500 (92,9% in 20 anni) e il 98,4% dei fondi
azionari globali in euro peggio dell'indice mondiale; quasi nessun fondo resta fra i migliori
per piu' anni. Quindi un ETF mondiale a basso costo batte gia' la maggior parte dei
professionisti, mentre battere l'indice si puo' solo tentare con regole provate.

Proposta completa: https://claude.ai/artifact/BS3kFULjB5ZZNsgYUGQZLb

## Decisione

- Cinque modalita' (`engines/modes/profile.py`, testi e prodotti in `config/modalita.json`):
  Pilota automatico (100% ETF mondiale), **Nucleo + satellite** (75% ETF mondiale + 25%
  strategia promossa, predefinita), Fattori sistematici (100% strategia promossa, solo se e'
  il multifattore), Cacciatore di occasioni (75% ETF mondiale + 25% titoli che la scheda
  indica da comprare, al massimo 10% ciascuno), Prudente (azioni 25/45/60% secondo il calo
  sopportabile, oro 10%, il resto titoli di Stato in euro).
- Cinque domande (obiettivo, anni, calo sopportabile, tempo, interesse per le aziende, piu'
  capitale, versamento e cifra obiettivo); regole di scelta fisse e scritte nel modulo.
  La probabilita' di arrivare all'obiettivo usa il simulatore Monte Carlo esistente (ADR
  0040) sui dati della modalita'; satellite e occasioni sono simulati come l'ETF mondiale
  (nessun vantaggio dato per scontato).
- Prodotti acquistabili in Italia, verificati il 2026-12-17 su justETF: VWCE (IE00BK5BQT80,
  TER 0,14% dal 28 luglio 2026; storia da VWRL), iShares Core EUR Govt Bond Acc (IEGS,
  IE0008U15456, TER 0,07%; storia approssimata con IEF in euro), oro SGLN/PPFB (IE00B4ND3602).
- Promozione del satellite (`engines/modes/promotion.py`): una strategia della Taratura
  (ADR 0033) guida il satellite solo se nelle ultime tarature con l'universo storico batte
  l'S&P 500 in entrambe le meta' sia a 10 sia a 16 anni e se lo Sharpe sgonfiato (ADR 0043)
  da' almeno il 95%. Fra le promosse vince quella con la meta' peggiore piu' alta. Nessuna
  promossa: il satellite resta nell'ETF mondiale. La lista dei titoli e' quella dell'ultima
  taratura (`ultimi_pesi`); se ha piu' di 100 giorni la pagina chiede di rifarla. Gli ETF
  americani si comprano con l'equivalente europeo di `config/ucits.json` (ADR 0045).
- Piano del mese (`engines/modes/monthly.py`): il versamento va prima alle quote piu' sotto
  l'obiettivo; ordini con commissione oltre lo 0,5% rimandati e sommati al piu' grande;
  vendite proposte solo oltre la regola 5/25, con imposta stimata (26%) se si conosce il
  versato, e sempre facoltative (si dice in quanti mesi bastano i versamenti). Un satellite
  con posizioni sotto 250 EUR (o sotto commissione / 0,5%) resta nell'ETF mondiale.
- Profilo, modalita' scelta e posizioni in `config/profilo_investitore.json` (fuori da git,
  come la watchlist aggiunta). API: `GET /api/v1/modes`, `POST /api/v1/modes/suggest`,
  `PUT /api/v1/modes/profile`, `GET /api/v1/modes/plan`. Pagina "Inizia qui" (`/inizia`),
  primo link del menu.

## Conseguenze

- Nessuna migrazione: niente si salva nel database.
- Finche' le tarature a 10 e 16 anni non promuovono una strategia, Nucleo + satellite
  equivale al Pilota automatico: e' voluto.
- La lista del satellite si aggiorna solo rifacendo la taratura; il calcolo leggero mensile,
  la promozione automatica e il promemoria Telegram sono il passo M.4. L'Arena contro i fondi
  reali e "Copia i maestri" (13F) sono M.2 e M.3.
- Non e' consulenza finanziaria: le regole sono fisse e provate sul passato, i prodotti vanno
  ricontrollati (costi, KID) prima di comprare.
