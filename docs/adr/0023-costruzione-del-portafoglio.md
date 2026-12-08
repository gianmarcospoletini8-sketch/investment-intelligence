# ADR 0023: costruzione del portafoglio senza previsioni di rendimento

- Stato: accettata (8 dicembre 2026), Fase 4.4
- Valori dal progetto della Fase 4 (approvato il 7 dicembre 2026): limite 10% per titolo
  e 30% per settore, niente vendite allo scoperto, covarianza Ledoit-Wolf, costi inclusi.

## Contesto
I pesi di un portafoglio si possono scegliere in molti modi. I metodi che usano
rendimenti attesi stimati dai prezzi passati (media-varianza "classica") amplificano gli
errori di stima e danno pesi estremi e instabili (Michaud 1989); 1/N e' difficile da
battere fuori campione (DeMiguel, Garlappi e Uppal 2009). Serve confrontare metodi
robusti, con i loro costi e la loro incertezza, senza mai produrre ordini.

## Decisione
- Nuovo pacchetto puro `iip.engines.construction`:
  - `covariance.ledoit_wolf`: restringimento verso la varianza media per l'identita'
    (Ledoit e Wolf 2004), intensita' stimata dai dati;
  - `optimize`: pesi uguali, inverso della volatilita', varianza minima, parita' di
    rischio (Spinu 2013 senza vincoli attivi, altrimenti scarto minimo dalla quota
    uguale), massimo Sharpe; vincoli: somma 1, pesi tra 0 e il massimo per titolo,
    massimo per settore; SLSQP di SciPy.
- **Massimo Sharpe solo con rendimenti attesi scritti dall'utente**
  (`costruzione.rendimenti_attesi`), mai stimati dai prezzi.
- `engines.portfolio.construction`: proposte per gli stessi titoli del portafoglio
  (esclusi quelli senza prezzi recenti), sulla matrice dei rendimenti giornalieri in
  euro dell'ADR 0021 (ultime 504 sedute), con la stessa liquidita' del portafoglio
  attuale (il metodo divide solo la parte investita). Per ogni metodo e per il portafoglio attuale:
  volatilita' attesa, VaR ed ES storici, numero effettivo di titoli, quota di rischio
  del titolo piu' rischioso, rotazione, costi di negoziazione stimati (modello dei
  costi del portafoglio) e imposta sulle vendite in guadagno se attiva.
- **Incertezza**: intervallo 5-95% dei pesi su 100 ricampionamenti a blocchi
  (bootstrap stazionario, blocchi medi di 21 sedute, seme fisso).
- **Limiti impossibili**: se il limite per titolo o per settore non permette di investire
  tutto (es. tre settori con il 30% ciascuno), si usa il minimo che lo permette e lo si
  dice; con limiti stretti rispetto al numero di titoli si avvisa che i metodi danno pesi
  simili.
- I metodi a covarianza sono anche **strategie del backtest** (`inverso_volatilita`,
  `varianza_minima`, `parita_rischio`, parametri `giorni` e `peso_massimo`), con
  rendimenti in euro al cambio noto alla data: si provano con walk-forward, Sharpe
  deflazionato e PBO della Fase 3.4 (ADR 0016).
- Blocco `costruzione` nel file del portafoglio; risultato in `costruzione` /
  `costruzione_reason` del calcolo `portafoglio` (versione 1.2), in `calc_run`.

## Conseguenze
- Le proposte descrivono gli ultimi due anni: una covarianza diversa domani da' pesi
  diversi. Gli intervalli lo mostrano; il backtest dice se il metodo avrebbe aiutato.
- Il confronto riguarda solo i titoli gia' scelti: scegliere quali titoli tenere resta
  compito dello screener e dell'analisi.
- Imposte stimate in modo semplice: plusvalenza latente proporzionale alla quota venduta,
  senza compensazione con minusvalenze pregresse.
