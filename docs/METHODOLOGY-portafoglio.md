# Metodologia: portafogli e rischio (Fase 4)

Progetto della fase: Claude Doc "Fase 4 — Portafoglio e rischio: progetto" (approvato il
7 dicembre 2026). Decisioni: ADR 0019 e seguenti. Strumento di ricerca, non consulenza
finanziaria.

## 1. Portafogli modello (Fase 4.1, ADR 0019)

### Descrizione
File JSON (esempio `config/portafoglio_esempio.json`):

| Campo | Significato | Predefinito |
| --- | --- | --- |
| `nome` | nome del portafoglio (lettere, cifre, spazi, `.`, `-`, `_`) | obbligatorio |
| `dal`, `al` | periodo; `al` vuoto = fino all'ultimo dato noto | `dal` obbligatorio |
| `capitale_iniziale_eur` | capitale in euro (ignorato con `quantita`) | 10.000 |
| `pesi` | quota del patrimonio per titolo, somma al massimo 1 | uno tra `pesi` e `quantita` |
| `quantita` | azioni comprate alla prima seduta e tenute | |
| `ribilanciamento` | `nessuno`, `settimanale`, `mensile`, `trimestrale` | `trimestrale` |
| `soglia_scostamento` | si opera solo se un peso esce dalla banda (punti di peso) | 0,05 |
| `benchmark` | pesi di confronto, stesse regole e costi | nessuno |
| `esecuzione` | `apertura` o `chiusura` della seduta dopo la decisione | `apertura` |
| `costi` | commissioni, spread, imposte sulle transazioni (sezione 8 di METHODOLOGY-quant) | come il backtest |
| `tasse_plusvalenze` | 26% su plusvalenze e dividendi, minusvalenze compensabili 4 anni | no |
| `rendimento_uscita` | rendimento ipotizzato all'uscita dal listino | -30% |
| `soglia_minima_ordine` | nessun ordine sotto questa quota del patrimonio | 0,01 |
| `confidenza_minima` | sotto questa qualita' dei dati la posizione e' segnalata | 0,5 |

### Ricostruzione
1. Calendario = sedute con prezzi validati noti tra `dal` e `al`.
2. Alla prima seduta e a ogni data di ribilanciamento il portafoglio chiede i pesi
   obiettivo dei titoli negoziabili (prezzo noto negli ultimi 4 giorni). Un titolo non
   negoziabile resta in liquidita', con avviso.
3. Soglia: dopo la prima data si opera solo se `max |peso corrente - obiettivo|` supera
   `soglia_scostamento`. I pesi correnti usano il cambio noto alla data; un cambio non
   noto conta come fuori banda.
4. Gli ordini si eseguono alla seduta successiva (apertura se disponibile, altrimenti
   chiusura, dichiarato), vendite prima degli acquisti, senza leva: se la liquidita' non
   basta gli acquisti si riducono in proporzione.
5. Ogni giorno: interessi sulla liquidita' al tasso a breve in euro (BCE 3 mesi) se
   disponibile, dividendi alla data di stacco, cambio BCE del giorno (ultimo entro 7
   giorni), uscite dal listino al rendimento di uscita.

La logica e' quella del backtest (ADR 0016): le decisioni usano solo la vista as-of, i
rendimenti realizzati la conoscenza finale dei dati.

### Risultati
- Valore giornaliero in euro del portafoglio e del benchmark (stesso capitale iniziale).
- Rendimento annuo, volatilita', massimo calo, con intervalli al 95% (bootstrap
  stazionario, sezione 2 di METHODOLOGY-quant); differenza annua dal benchmark.
- Posizioni a fine periodo: peso effettivo e obiettivo, valore in euro e in valuta,
  quantita' implicita = valore / ultima chiusura della fonte, costo fiscale (acquisti +
  costi, ridotto in proporzione alle vendite), plus/minus latente.
- Esposizioni per settore (watchlist) e per valuta, liquidita' inclusa.
- Costi, imposte, dividendi, ribilanciamenti eseguiti e date saltate perche' in banda.
- Confidenza = `sum(peso_i * qualita'_i) / sum(peso_i)` sui titoli investiti, con la
  qualita' della serie prezzi (ADR 0013).

### Limiti
- Quote frazionarie: nessun arrotondamento ad azioni intere.
- Con `quantita` l'acquisto avviene alla seduta dopo la prima: le quantita' eseguite
  possono differire di poco da quelle scritte.
- Con prezzi rettificati per gli split (yfinance) la quantita' implicita e' in azioni di
  oggi, non in quelle dell'epoca.
- L'universo e' quello scelto dall'utente: nessuna correzione per i titoli falliti non
  inclusi (survivorship bias a carico di chi scrive il portafoglio).

## 2. Misure di rischio (Fase 4.2, ADR 0021)

Parametri (blocco `rischio` del file del portafoglio):

| Campo | Significato | Predefinito |
| --- | --- | --- |
| `livello` | livello di confidenza di VaR ed ES | 0,975 |
| `finestra_sedute` | sedute dei rendimenti per le misure del portafoglio di oggi | 504 (2 anni) |
| `lambda_ewma` | peso dei giorni passati nella covarianza EWMA | 0,94 |
| `finestra_verifica` | sedute usate per prevedere il VaR nella verifica | 250 |

### Rendimenti in euro
Per ogni titolo: livelli di rendimento totale as-of (ADR 0013) divisi per il cambio
BCE (unita' per euro) del giorno o dell'ultimo giorno entro 7. Calendario = unione
delle sedute dei titoli dal primo giorno in cui tutti hanno un prezzo; nei giorni senza
seduta il livello resta l'ultimo noto (rendimento zero, recuperato il giorno dopo).

### Portafoglio di oggi
`r_p,t = sum_i w_i r_i,t`, con i pesi a fine periodo (liquidita' a rendimento zero).

- Storico: VaR = quantile `livello` delle perdite `-r_p` (interpolazione lineare);
  ES = media delle perdite >= VaR.
- Normale: `VaR = -(mu - z sigma)`, `ES = -(mu - sigma phi(z) / (1 - livello))`, con
  `mu` media di `r_p`, `sigma^2 = w' Sigma w` (covarianza campionaria), `z` quantile
  normale standard.
- EWMA: `Sigma_t = lambda Sigma_t-1 + (1 - lambda) r_t r_t'`, inizio dalla covarianza
  delle prime 30 sedute, media zero (RiskMetrics 1996).
- In euro: misura x valore del portafoglio a fine periodo.
- Volatilita' annua = `sigma sqrt(252)`.
- Contributi: `RC_i = w_i (Sigma w)_i / sigma`, riportati come `RC_i / sigma`.

### Verifica del VaR
Sui rendimenti giornalieri realizzati del portafoglio (ricostruzione della sezione 1):
per ogni giorno t, VaR storico dai `finestra_verifica` rendimenti prima di t;
superamento se `-r_t > VaR_t`. Con n giorni e x superamenti, p = 1 - livello:

- Kupiec: `LR = -2 ln[(1-p)^(n-x) p^x] + 2 ln[(1-x/n)^(n-x) (x/n)^x]`, chi quadro 1.
- Christoffersen: transizioni n00, n01, n10, n11 tra giorni con e senza superamento;
  `LR_ind` confronta probabilita' unica e probabilita' condizionate (chi quadro 1);
  `LR_cc = LR_pof + LR_ind` (chi quadro 2).
- Esito: coerente se entrambi i p-value >= 0,05; altrimenti "sottostima" (troppi
  superamenti), "prudente" (troppo pochi) o "superamenti raggruppati".

### Limiti
- Simulazione storica: il futuro puo' contenere perdite mai viste nella finestra
  (per questo gli stress test della Fase 4.3).
- La normale sottostima le code grasse; l'EWMA reagisce in fretta ma dimentica in fretta.
- Orizzonte di un giorno: nessuna estensione a 10 giorni con la radice del tempo, che
  presuppone rendimenti indipendenti.
- Titoli con una sola fonte di prezzo (europei) pesano nelle misure come gli altri.

