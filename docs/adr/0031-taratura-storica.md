# ADR 0031 — Taratura storica delle regole di acquisto

Stato: accettata, Fase 5

## Contesto

Con le regole dell'ADR 0030, il 9 dicembre 2026 nessuno dei 16 titoli della watchlist era
sotto il prezzo di ingresso (il piu' vicino, COP, il 39% sopra): il software diceva
"Non comprare" per tutti. Il prezzo di ingresso somma due prudenze (DCF Base spesso sotto
il mercato e margine di sicurezza del 20-40%). Prima di cambiare le soglie l'utente ha
scelto di misurare.

## Decisione

- `analysis/calibration.py` rigioca `run_decisions` a ogni fine mese degli ultimi N anni
  (5 se non indicato, massimo 10), con i soli dati noti allora, dentro un punto di
  salvataggio del database poi annullato: nessuna scheda, valutazione o calcolo del passato
  resta salvato. Si salva un solo `calc_run` con modello `taratura`.
- L'azione e' quella del piano (ADR 0030) con prezzo di ingresso calcolato, senza
  portafoglio.
- L'esito si misura con i prezzi di oggi: rendimento totale a 12 mesi (365 giorni) del
  titolo e differenza con il suo `benchmark` della watchlist, ognuno nella sua valuta.
- `engines/decision/calibration.py` (puro) calcola: azioni per anno e per titolo,
  quantili della distanza dall'ingresso, esito per azione, scenari "e se l'ingresso fosse
  piu' alto di 10/20/30/40 punti" (stesse regole di qualita' e confidenza), correlazione
  di Spearman tra distanza ed eccesso di rendimento, conclusioni in parole semplici.
- Si lancia da `iip taratura [--anni N]`, da `POST /api/v1/calibration` (in background,
  con avanzamento) e dalla pagina Taratura.

## Conseguenze

- Le soglie si scelgono poi con i numeri della taratura (prossimo passo), non a occhio.
- Limiti dichiarati in pagina: universo di oggi (bias di sopravvivenza), osservazioni
  mensili sovrapposte sui 12 mesi (non indipendenti), pochi titoli; il punteggio di prezzo
  del passato non ha lo sconto DCF salvato (non entra nell'azione).
- Tempo: ogni mese ricalcola tutte le valutazioni; alcuni minuti sul PC.

## Aggiornamento: segnali a confronto (taratura 1.1)

La prima taratura reale (5 anni) ha mostrato che la distanza dal prezzo di ingresso DCF non
prevede i rendimenti (Spearman 0,04, p 0,37) e che i "compra" erano quasi tutti petroliferi
a utili di picco, andati peggio dell'indice. L'utente ha scelto di confrontare altri segnali
e tenere il migliore. La taratura ora calcola, per ogni scheda e con i soli dati noti alla
data:

- **Regole di oggi (DCF)**: l'azione "Compra a scaglioni".
- **Economico rispetto alla sua storia**: media dei percentili del rendimento degli utili
  (1/P/E) e del flusso di cassa rispetto ai mesi precedenti dello stesso titolo (almeno 24),
  nel 20% piu' alto; qualita' e confidenza non basse.
- **Utili medi del ciclo**: utili per azione medi dei 36-84 mesi precedenti (dal P/E e dal
  prezzo di ogni mese) pari ad almeno il 6% del prezzo; qualita' e confidenza non basse.
  Gli anni in perdita (P/E non disponibile) restano fuori dalla media: limite dichiarato.
- **Qualita' e andamento**: pilastro qualita' da 60, andamento 12-1 positivo e prezzo sopra la
  media a 200 giorni.

Per ognuno: occasioni, titoli, esito a 12 mesi rispetto all'indice, risultato nella prima e
nella seconda meta' del periodo. Il migliore e' il segnale con almeno 30 esiti, meglio della
media di tutte le schede in entrambe le meta' e con il risultato piu' alto; se nessuno lo e',
nessuno viene scelto. Il periodo predefinito passa a 10 anni. Il piano d'azione (ADR 0030)
cambia solo dopo aver visto i risultati reali, con un'altra PR.

## Aggiornamento: simulazione con 10.000 euro

Le medie a 12 mesi non dicono quanto avrebbe reso un portafoglio vero (la liquidita' ferma,
i costi, le sovrapposizioni). La taratura ora simula anche un portafoglio da
`IIP_PAPER_CAPITAL_EUR` (10.000 euro) per ogni segnale (`engines/decision/simulation.py`):

- si parte tutto in liquidita', che non rende nulla;
- a ogni fine mese, per ogni titolo con il segnale attivo, si compra il 2,5% del valore del
  portafoglio (un quarto della posizione massima), fino al 10% per titolo e finche' c'e'
  liquidita'; acquisti sotto 10 euro non si fanno;
- l'ordine si esegue al livello di 3 giorni dopo (la seduta successiva, non il prezzo gia'
  visto); ogni acquisto si rivende dopo 12 mesi;
- commissione 0,10% con minimo 2,50 euro per ordine; niente tasse;
- tutto in euro con il cambio BCE del giorno, rendimento totale (dividendi reinvestiti);
  un mese senza prezzo tiene l'ultimo valore noto.

Confronti: due indici di riferimento, separati, S&P 500 (ETF SPY) e FTSE All-World (ETF
VWRL, Euronext Amsterdam, in euro; nella watchlist con `"riferimento": true`, cioe' prezzi
scaricati ma titolo non analizzato), e la watchlist a pesi uguali, comprati all'inizio e
tenuti (solo i titoli con un prezzo alla prima data, pesi
riscalati). Per ognuno: valore finale, rendimento totale e annuo, calo massimo a fine mese,
operazioni, costi e liquidita' media. La watchlist di oggi esclude i titoli usciti dal
listino: il passato risulta piu' favorevole del vero.

## Aggiornamento: regole di vendita a confronto (simulazione 2.0)

Vendere sempre dopo 12 mesi misura i segnali, ma non e' una regola da portafoglio vero. Per
ogni segnale di acquisto la simulazione prova ora quattro regole di vendita, con gli stessi
acquisti e costi:

- **dopo 12 mesi** (come prima);
- **il segnale si spegne**, con un margine rispetto all'acquisto per non comprare e vendere
  di continuo: DCF = prezzo sopra il valore Base (zona prezzo pieno o sopra il Bull); storia =
  convenienza tornata sotto la mediana della propria storia (acquisto dall'80esimo
  percentile); ciclo = utili medi sotto il 4% del prezzo, cioe' oltre circa 25 volte (acquisto
  da 17 volte); qualita' e andamento = andamento 12-1 negativo o prezzo sotto la media a 200
  giorni;
- **sopra il valore Bull** del DCF (zona della scheda);
- **protezione**: -25% dal massimo di fine mese raggiunto da quando il titolo e' in
  portafoglio.

Un dato mancante non fa vendere. Nel mese della vendita il titolo non si ricompra. Si
aggiunge il possesso medio in mesi (posizioni ancora aperte contate fino alla fine). La pagina
mostra per il segnale scelto le quattro regole con gli indici, e una tabella con tutte le 16
combinazioni (rendimento annualizzato e calo massimo).

## Aggiornamento: soldi non usati nell'indice (simulazione 2.1) e valori fuori scala

Sui dati reali (10 anni) nessuna combinazione batteva l'S&P 500: in media il 70% del
portafoglio restava in liquidita' che non rende. Un segnale va misurato contro l'indice che si
avrebbe comunque, quindi ogni combinazione si simula anche con i soldi non usati investiti in
un ETF di base (VWRL, FTSE All-World; SPY se VWRL non ha prezzi dall'inizio del periodo): per
comprare un titolo si vende ETF, con i soldi delle vendite si ricompra ETF, con le commissioni
su ogni passaggio. La pagina permette di scegliere "investiti nell'ETF" o "fermi in
liquidita'".

Scheda decisionale 1.2 (`judge.SCALE_MAX`): un valore Base oltre 10 volte il prezzo o sotto un
decimo e' quasi sempre un errore nei dati (unita', azioni, utili di un anno eccezionale) e non
un'occasione. Il metodo (DCF o multipli) si scarta con il motivo scritto; se resta l'altro
metodo si usa quello, altrimenti la scheda e' "non valutabile". Caso reale: COP con distanza
dall'ingresso -100% per 10 anni, 51 dei 139 "compra" del DCF.

### Modello ETF per i soldi non usati (`engines/decision/etf_allocation.py`)

Richiesta dell'utente: i soldi non usati dai segnali seguono una strategia propria fra piu'
ETF (FTSE All-World VWRL, S&P 500 SPY, Europa EXSA, Nasdaq-100 QQQ, Emergenti EEM; nella
watchlist con `"riferimento": true`), scegliendo i piu' convenienti, senza prezzi futuri.
Una regola singola ("il piu' sceso" o "il piu' forte") e' stata scartata perche' troppo
fragile. Il modello, con regole fissate prima di guardare i risultati:

1. a ogni fine mese un punteggio per ETF, media dei ranghi di tre parti: andamento 12-1,
   sconto rispetto alla media dei 36 fine mese, volatilita' a 12 mesi (le ultime due: piu'
   basso = meglio); servono almeno 13 mesi di storia, prima tutto sul primo ETF disponibile;
2. i 3 ETF migliori, pesi inversi alla volatilita', al massimo 60% l'uno;
3. filtro di tendenza: sotto la media dei 10 fine mese l'ETF non si compra e la sua quota
   resta in liquidita';
4. si scambia un ETF solo se il suo peso si sposta di oltre 5 punti (commissioni basse).

La liquidita' (in ogni variante) rende il tasso BCE AAA a 3 mesi noto a quella data, se c'e'.
Confronti aggiunti: il modello da solo e i 5 ETF a pesi uguali comprati e tenuti. Limite: per
gli ETF non ci sono rapporti prezzo/utili storici gratuiti, quindi la convenienza si misura
solo dal prezzo.

### Varianti del modello ETF, piu' ETF e piu' titoli (modello 1.1, simulazione 2.2)

Prima taratura reale a 10 anni: con i soldi non usati sempre in SPY tutte le regole battono
l'indice (+15,1/+16,4% l'anno contro +14,1%), mentre il modello ETF da solo fa +7,4%. Con
solo SPY ed EXSA disponibili il modello non sceglie (ne tiene 3), e il filtro di tendenza
costa (pesi uguali delle stesse 2 ETF: +11,8%). Decisione:

- tre varianti fissate prima di vedere i nuovi risultati, simulate e mostrate affiancate:
  `modello` (regole sopra), `modello_senza_filtro` (senza la regola 3), `modello_forza`
  (i 2 ETF con l'andamento 12-1 piu' alto, pesi uguali, nessun filtro);
- per ogni risultato il rendimento annualizzato nella prima e nella seconda meta' del
  periodo: si sceglie la variante che tiene in entrambe, non quella che vince di piu';
- piu' ETF candidati con storia lunga: MSCI World (IWDA), piccole societa' USA (IWM), titoli
  di Stato USA 7-10 anni (IEF), oro (GLD), tutti `riferimento`;
- piu' titoli, scelti con una regola e non a posteriori: le maggiori societa' del S&P 500 per
  capitalizzazione a fine 2016 non ancora presenti (AMZN, HD, BRK-B, JPM, WFC, BAC, V, JNJ,
  PFE, MRK, UNH, META, VZ, CMCSA, INTC, ORCL, CSCO, IBM, PM) piu' ABBV per completare il
  settore Sanita'. Escluse GE e T (scorpori che i prezzi non trattano come dividendi) e DIS
  (cambio di CIK nel 2019, bilanci precedenti sotto un altro codice). Restano piccoli
  scorpori non corretti (IBM 2021, PFE 2020, MRK 2021): rendimenti leggermente sottostimati.
