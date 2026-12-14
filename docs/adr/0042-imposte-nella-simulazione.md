# ADR 0042 — Imposte italiane e bollo nella simulazione della taratura

Stato: accettata (checklist N1 "Tasse dentro il backtest", 12 dicembre 2026)

## Contesto

La simulazione da 10.000 euro della taratura (ADR 0031, 0033) confrontava le strategie con
l'S&P 500 comprato e tenuto al lordo delle imposte. Per un investitore italiano chi vende
spesso paga il 26% a ogni guadagno e perde la capitalizzazione di quella somma, mentre chi
tiene l'indice rinvia l'imposta alla fine: al lordo le strategie che ruotano sembrano
migliori di quanto sono. Il backtest della Fase 3 aveva gia' un'imposta facoltativa
(`engines/backtest/costs.py`), la taratura no.

## Decisione

- Simulazione 2.4 (`engines/decision/simulation.py`), con le regole del regime
  amministrato (ADR 0039):
  - 26% a ogni vendita in guadagno, al netto delle commissioni di acquisto e vendita;
  - titoli: plusvalenze compensate con le minusvalenze dello zainetto, le piu' vecchie
    prima, valide fino al 31 dicembre del quarto anno successivo;
  - ETF (anche quelli americani usati come equivalenti dei corrispondenti europei):
    guadagni tassati per intero, perdite nello zainetto; le strategie a pesi che scelgono
    titoli li tassano come titoli;
  - bollo 0,2% l'anno sul valore di titoli ed ETF, un dodicesimo a fine mese, pagato con
    la liquidita' o, se non basta, vendendo una piccola parte di ogni posizione (senza
    imposta su quella frazione: differenza trascurabile);
  - ogni punto della curva e' il **valore netto se si vendesse tutto quel giorno**: si toglie
    l'imposta sui guadagni non realizzati, tenendo conto dello zainetto. Cosi' rendimento
    annuo, due meta', calo massimo e grafico sono tutti al netto e confrontabili con
    l'indice comprato e tenuto.
- Di norma acceso: casella "Con imposte italiane" nella pagina Taratura, `imposte` nella
  richiesta API, `iip taratura --lordo` per la versione al lordo. La scelta si salva nei
  parametri del calcolo; nuove colonne "Imposte e bollo" (pagate + bollo + imposta finale).
- I dividendi restano lordi (livelli a rendimento totale): ritenute estere e 26% sui
  dividendi sono il punto "dividendo netto reale" della checklist.

## Conseguenze

- Le tarature salvate prima restano al lordo (versione 2.3): per confrontare bisogna
  rilanciare la taratura.
- La regola di promozione delle strategie (battere l'S&P 500 in entrambe le meta') ora si
  applica al netto: e' piu' severa per le strategie che vendono spesso.
