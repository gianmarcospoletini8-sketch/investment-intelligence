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


## 3. Prove di stress ed esposizioni (Fase 4.3, ADR 0022)

Tutto sui pesi di fine periodo `w_i` (portafoglio di oggi, liquidita' a rendimento zero)
e sui livelli di rendimento totale in euro `L_i(t)` della sezione 2. Effetto in frazione
del patrimonio; in euro = effetto x valore a fine periodo.

### Crisi passate
Per uno scenario (inizio s, fine e): `m_i = L_i(e') / L_i(s') - 1`, con s' ed e' le
ultime sedute non oltre s ed e (al massimo 7 giorni prima). Effetto = `sum w_i m_i`
sui titoli coperti; copertura = `sum_coperti w_i / sum w_i`. Il benchmark si calcola
solo se tutti i suoi componenti sono coperti.

| Scenario | Picco | Minimo |
|---|---|---|
| Crisi finanziaria 2008 | 2007-10-09 | 2009-03-09 |
| Pandemia 2020 | 2020-02-19 | 2020-03-23 |
| Inflazione e rialzo dei tassi 2022 | 2022-01-03 | 2022-10-12 |
| Annuncio dei dazi USA 2025 | 2025-04-02 | 2025-04-08 |

Date di chiusura del S&P 500. Altre crisi: `"stress": {"scenari": [{"nome": "...",
"dal": "AAAA-MM-GG", "al": "AAAA-MM-GG"}]}`.

### Scenari ipotetici
- Rendimenti settimanali: composizione dei rendimenti giornalieri in euro per
  settimana ISO, ultime 504 sedute comuni; servono almeno 52 settimane.
- **Mercato** (`stress.mercato`, default -20%): `beta_i` = pendenza OLS dei rendimenti
  settimanali del titolo su quelli del benchmark (pesi del benchmark, ribilanciato ogni
  giorno). Effetto = `sum w_i beta_i shock`; si mostra anche `beta_p = sum w_i beta_i`.
- **Cambio** (`stress.cambio`, default 10%): due scenari, euro +x e -x contro tutte le
  valute. Movimento dei titoli non in euro = `1/(1 +- x) - 1`.
- **Tassi** (`stress.tassi_pb`, default +100): `b_i` = pendenza OLS dei rendimenti
  settimanali sulla variazione settimanale del decennale della valuta del titolo (punti
  percentuali; ultimo valore entro 10 giorni dalla fine della settimana). Effetto =
  `sum w_i b_i (pb / 100)`. I titoli con |t| < 2 sono elencati.
- Errori standard di beta e sensibilita': robusti all'eteroschedasticita' (White,
  Newey-West senza ritardi).

### Esposizioni
- Settore, valuta, paese: somma dei pesi; la liquidita' compare a parte.
- Concentrazione: `HHI = sum (w_i / W)^2` con `W = sum w_i`; titoli effettivi = 1/HHI.
  Soglie indicative `stress.limite_titolo` (10%) e `stress.limite_settore` (30%).
- Fattori: rendimenti giornalieri del portafoglio di oggi (fino a 2520 sedute comuni)
  composti per mese (solo mesi completi), convertiti in dollari con il cambio BCE di
  fine mese, `r_USD = (1 + r_EUR) X_t / X_{t-1} - 1` (X = dollari per euro); regressione
  FF5 + momentum con Newey-West (sezione 6 di METHODOLOGY-quant.md). Servono 24 mesi.

### Limiti
- Scenari lineari: beta e sensibilita' stimati in tempi normali; nelle crisi le
  correlazioni salgono.
- Le crisi passate usano i pesi di oggi, non il portafoglio di allora, e solo i titoli
  con prezzi in quel periodo (con 10 anni di storia, il 2008 non e' coperto).
- Il cambio e' solo traduzione: nessun effetto sui prezzi locali.
- Non sono previsioni ne' consulenza finanziaria.

## 4. Costruzione del portafoglio (Fase 4.4, ADR 0023)

### Covarianza
Rendimenti giornalieri in euro `X` (T sedute x N titoli, ultime `finestra_sedute`),
centrati. `S = X'X / T`, `m = tr(S) / N`, `F = m I`.
`d2 = ||S - F||^2`, `b2 = (1/T^2) sum_t ||x_t x_t' - S||^2`, `delta = min(1, b2 / d2)`,
`Sigma = delta F + (1 - delta) S` (Ledoit e Wolf 2004). L'intensita' `delta` e' riportata.

### Metodi (somma 1, 0 <= w_i <= limite_titolo, somma per settore <= limite_settore)
- Pesi uguali: 1/N, riportato dentro i vincoli (proiezione euclidea).
- Inverso della volatilita': `w_i ∝ 1 / sigma_i`, proiettato dentro i vincoli.
- Varianza minima: `min w' Sigma w`.
- Parita' di rischio: senza vincoli attivi `y = argmin 1/2 y' Sigma y - sum (1/N) ln y_i`,
  `w = y / sum y` (Spinu 2013): contributi `w_i (Sigma w)_i / w' Sigma w` tutti uguali a
  1/N. Se viola i limiti: `min sum_i (w_i (Sigma w)_i / w' Sigma w - 1/N)^2` nei vincoli.
- Massimo Sharpe: `max (w' mu - rf) / sqrt(w' Sigma w)` con `mu` = rendimenti attesi
  dichiarati (annui, convertiti a giornalieri) e `rf` = `tasso_privo_di_rischio` (2%).

### Misure per ogni proposta
- Volatilita' annua `sqrt(252 w' Sigma w)`; VaR ed ES storici di `X w` al livello del
  blocco `rischio`; titoli effettivi `1 / sum w_i^2`; quota di rischio massima (Euler).
- Le proposte tengono la liquidita' di oggi `c`: pesi del metodo x `(1 - c)`; limiti per
  titolo e settore applicati alla parte investita. Cosi' il confronto con il portafoglio
  attuale riguarda solo come si divide l'investito.
- Rotazione = `1/2 sum |w_i - w_i^attuale|`.
- Costi: per ogni titolo, ordine di `|w_i - w_i^attuale| x patrimonio` con commissioni,
  spread per fascia di volume medio e imposta sulle transazioni (sezione 8 di
  METHODOLOGY-quant.md). Imposta: 26% x plusvalenza latente x quota venduta.
- Intervalli: 100 ricampionamenti a blocchi della finestra (bootstrap stazionario,
  blocchi medi di 21 sedute), pesi ricalcolati, quantili 5% e 95%.

### Nel backtest
Strategie `inverso_volatilita`, `varianza_minima`, `parita_rischio`: a ogni data di
ribilanciamento, covarianza Ledoit-Wolf sui rendimenti in euro delle ultime `giorni`
sedute noti alla data (cambio BCE del giorno), limite `peso_massimo` (alzato a 1/N se
serve), titoli con almeno l'80% della finestra.

### Limiti
- Stima sul passato recente: non e' una previsione.
- Nessun limite di rotazione per ribilanciamento: la rotazione e i costi sono mostrati
  per decidere.
- Non e' consulenza finanziaria.

## 5. Rendimento e attribuzione (Fase 4.5, ADR 0024)

### Versamenti e prelievi
Nel file: `"versamenti": {"2025-03-15": 2000, "2026-01-10": -1000}` (euro; positivo =
versamento, negativo = prelievo; solo con `pesi`). Il movimento entra in liquidita'
all'inizio della prima seduta dalla data in poi e il portafoglio torna ai pesi
obiettivo (ordini eseguiti come sempre alla seduta dopo). Il benchmark riceve gli stessi
movimenti.

### Rendimento della strategia e dell'investitore
- Ponderato nel tempo (TWR): prodotto di (1 + r_t), con r_t = (V_t - F_t) / V_{t-1} - 1
  e F_t il movimento del giorno. Non dipende da quando arrivano i soldi.
- Ponderato per il denaro (MWR): tasso r che azzera
  -V_0 - sum F_i / (1+r)^(t_i) + V_T / (1+r)^T, con tempi in anni di 365,25 giorni.

### Brinson-Fachler
Ogni giorno t, con pesi w (portafoglio) e b (benchmark) della chiusura t-1 per
segmento s, rendimenti di segmento R_s e B_s e rendimento del benchmark B:
- allocazione (w_s - b_s)(B_s - B); selezione b_s(R_s - B_s); interazione
  (w_s - b_s)(R_s - B_s).
- Collegamento: effetto di periodo = somma_t (k_t / K) x effetto_t con
  k_t = (ln(1+R_t) - ln(1+B_t)) / (R_t - B_t) e K uguale sul periodo (Carino).
- Segmenti: settore se tutti i titoli ne hanno uno, altrimenti valuta; liquidita' a
  parte. "Costi, imposte, uscite" = differenza TWR effettiva - somma degli effetti.

### Effetto cambio
Per un titolo in valuta: (1 + r_euro) = (1 + r_locale)(1 + r_cambio); parte dovuta al
cambio = peso x (r_euro - r_locale), collegata con lo stesso metodo.

### Fattori
Regressione dei rendimenti mensili realizzati (in dollari) su Fama-French 5 + momentum
(Newey-West, come nella sezione 3); contributo = beta x premio medio annuo del fattore
nel periodo; alfa = intercetta x 12.

### Limiti
- Settori solo dalla watchlist; gli ETF non ne hanno, quindi con un benchmark di ETF
  l'attribuzione e' per valuta.
- Un titolo senza prezzo in un giorno (festivo) conta rendimento zero quel giorno.
- Non e' consulenza finanziaria.
