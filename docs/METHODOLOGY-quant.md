# Metodologia quantitativa (Fase 3)

Formule e regole dei moduli quantitativi. Ogni sezione indica il codice e i test.

## 1. Serie as-of (Fase 3.1, ADR 0013)

Codice: `backend/src/iip/engines/series/returns.py`. Test: `tests/unit/test_series.py`.

### Rendimenti

Con P la chiusura grezza, s il prodotto dei rapporti di split con data di stacco tra la
seduta precedente (esclusa) e quella corrente (inclusa), D la somma dei dividendi per azione
nella stessa finestra:

| Grandezza | Formula |
| --- | --- |
| Rendimento totale | r_t = s_t x (P_t + D_t) / P_(t-1) - 1 |
| Rendimento di prezzo | r_t = s_t x P_t / P_(t-1) - 1 |
| Livello rettificato | L_T = P_T; L_(t-1) = L_t / (1 + r_t) |
| Rendimento in euro | r_EUR = (1 + r) x X_(t-1) / X_t - 1, X = valuta per 1 EUR (BCE) |

Il dividendo si considera reinvestito alla chiusura del giorno di stacco (convenzione CRSP).
Yahoo usa un'altra convenzione (fattore 1 - D / P_(t-1) sul giorno precedente): i livelli
differiscono per termini di secondo ordine.

Uno split e un dividendo nello stesso giorno: il dividendo e' per azione nuova, quindi
moltiplicato per s. Un evento che cade in un giorno senza seduta vale per la seduta
successiva.

Verifica su un valore noto: split 4:1 di Apple del 31/8/2020, chiusure grezze 499,23 e
129,04 USD, rendimento 129,04 x 4 / 499,23 - 1 = +3,39%.

### Dati usati

- Solo barre ed eventi con `known_at` <= data as-of, solo eventi della stessa fonte.
  L'archivio restituisce gli eventi di ogni fonte separatamente (prima versione nota per
  fonte): fino all'8 dicembre 2026 una sola riga per evento uguale poteva togliere a una
  fonte il proprio split (Nvidia, 10 giugno 2024: -90% nella serie grezza di Tiingo).
  Chi usa gli split di tutte le fonti (capitalizzazione, chiusure rettificate per il beta)
  li conta una volta per data di stacco.
- Una sola fonte, una sola valuta, una sola rettifica per serie.
- Dividendi in valuta diversa dal prezzo: non sommati, segnalati.
- Fonte scelta: la prima delle preferenze della watchlist con rettifica nota.

### Giorni mancanti

| Giorni feriali saltati | Trattamento |
| --- | --- |
| 0-2 | festivita': rendimento valido |
| oltre 2 | buco: rendimento nel livello, escluso dalle statistiche, buco elencato |

Variazioni di almeno il 50% in una seduta sono segnalate, non escluse (la validazione dei
prezzi le ha gia' controllate con gli split noti).

### Qualita' della serie

q = fonte x copertura x rettifica x buchi x aggiornamento, in [0, 1].

| Fattore | Valore |
| --- | --- |
| fonte | punteggio di `METHODOLOGY-dati.md` (natura observed; concordanza 2 se almeno meta' dei giorni dell'ultimo anno e' confermata da un'altra fonte: e' il periodo che alimenta prezzo, momentum e volatilita', e l'unico coperto da EODHD gratuito per l'Europa; il backtest misura invece la conferma su tutto il periodo) |
| copertura | min(1, sedute / giorni feriali / 0,95) |
| rettifica | grezzi 1,0; rettificati per split 0,9; per split e dividendi 0,85 |
| buchi | 1 - rendimenti esclusi / rendimenti |
| aggiornamento | 1,0 se l'ultimo prezzo e' entro 5 giorni feriali dalla data, altrimenti 0,8 |

## 2. Trimestri e TTM

Codice: `backend/src/iip/engines/fundamentals/quarterly.py`. Test: `tests/unit/test_quarterly.py`.

- Esercizi dai periodi annuali di ricavi o utile netto; l'esercizio in corso inizia il
  giorno dopo l'ultimo chiuso.
- Sottoperiodi delimitati dalle date di fine dei progressivi (stesso inizio dell'esercizio)
  e dai trimestri riportati da soli; validi se lunghi 80-190 giorni.
- Voce di flusso: valore riportato per il sottoperiodo; altrimenti progressivo a fine
  periodo meno progressivo a fine periodo precedente (natura `derived`, nota con la
  differenza). Q4 = esercizio - 9 mesi.
- Voce di stato: valore alla fine del sottoperiodo.
- EPS e azioni medie: solo se riportati per il sottoperiodo; mai nel TTM.
- TTM: sottoperiodi contigui all'indietro dall'ultimo fino a 350-380 giorni; una voce
  entra solo se presente in tutti. Se dopo l'ultimo esercizio non ci sono periodi
  infrannuali, TTM = ultimo esercizio. Noto dal deposito piu' recente usato.

## 3. Capitalizzazione as-of

Codice: `backend/src/iip/engines/series/market_cap.py`.

capitalizzazione(T) = azioni(ultimo deposito noto a T) x split tra la data delle azioni e T
x chiusura grezza di T.

- Azioni: `dei:EntityCommonStockSharesOutstanding` (copertina), poi
  `us-gaap:CommonStockSharesOutstanding`, poi `ifrs-full:NumberOfSharesOutstanding`.
  Se mancano tutte (frequente nei bilanci ESEF): `ifrs-full:WeightedAverageShares`,
  media ponderata dell'esercizio, dichiarata come stima negli avvisi.
- Copertina e bilancio diversi di oltre il 10%: segnalato (possibili piu' classi).
- Azioni piu' vecchie di 200 giorni: segnalato.
- Prezzo rettificato per split accettato solo se scaricato entro 10 giorni dalla seduta;
  prezzo rettificato per dividendi o a rettifica sconosciuta: valore assente con il motivo.

## 4. Analisi tecnica (Fase 3.2, ADR 0014)

Codice: `backend/src/iip/engines/technical/`. Test: `tests/unit/test_technical.py`.

Prezzi: OHLCV rettificati per split (scala dell'ultima seduta). Se la fonte fornisce solo
prezzi rettificati anche per i dividendi, si usano quelli e si dichiara.

| Indicatore | Formula | Assestamento |
| --- | --- | --- |
| SMA n (20, 50, 200) | media delle ultime n chiusure | n |
| EMA n (12, 26) | E_t = a x C_t + (1 - a) x E_(t-1), a = 2/(n+1), seme = SMA dei primi n | 3n |
| RSI 14 (Wilder) | 100 - 100 / (1 + RS), RS = media di Wilder dei rialzi / dei ribassi (a = 1/n); seme = media semplice delle prime 14 variazioni | 3n |
| MACD 12-26-9 (Appel) | linea = EMA12 - EMA26; segnale = EMA9 della linea; istogramma = differenza | 3 x 26 + 9 |
| Bollinger 20, 2 | SMA20 +/- 2 x deviazione standard della popolazione (divisore n) | n |
| ATR 14 (Wilder) | media di Wilder del true range max(H-L, abs(H-C_prec), abs(L-C_prec)); primo TR = H-L | 3n |
| ADX 14 (Wilder) | +DM/-DM di Wilder, +DI = 100 x media(+DM)/ATR, DX = 100 x abs(+DI - -DI)/(+DI + -DI), ADX = media di Wilder di DX | 3 x 2n |
| Stocastico lento 14-3-3 (Lane) | %K grezzo = 100 x (C - min14)/(max14 - min14); %K = SMA3; %D = SMA3 di %K | n + 4 |
| OBV (Granville) | somma del volume con il segno della variazione di chiusura | - |
| Volatilita' storica 20, 60 | deviazione campionaria dei log-rendimenti x radice di 252 | n + 1 |
| Distanza da massimo/minimo 52 settimane | C / max(252) - 1; C / min(252) - 1 | 252 |
| Forza relativa 52 settimane | (C_t / C_(t-252)) / (B_t / B_(t-252)) - 1, stessa valuta | 253 |

Casi limite: RSI = 100 se non ci sono ribassi, 50 se non ci sono ne' rialzi ne' ribassi;
stocastico = 50 se massimo e minimo coincidono; un valore mancante interrompe le medie
esponenziali, che ripartono con un nuovo seme.

Verifica dell'RSI sull'esempio StockCharts (QQQQ, 14 giorni): primo valore 70,46 contro 70,53
pubblicato; la differenza viene dagli arrotondamenti a due decimali delle medie nel foglio.
Un'implementazione indipendente in q/kdb+ ottiene 70,46414 come questa piattaforma.

## 5. Statistiche di rendimento e rischio (Fase 3.3, ADR 0015)

Codice: `backend/src/iip/engines/quant/stats.py`. Test: `tests/unit/test_quant.py`.

Rendimenti giornalieri totali (sezione 1), nella valuta del titolo.

| Misura | Formula |
| --- | --- |
| Rendimento annuo | prodotto(1 + r)^(252 / n) - 1 |
| Volatilita' annua | deviazione campionaria di ln(1 + r) x radice di 252 |
| Sharpe | media(r - rf) / deviazione(r - rf) x radice di 252 |
| Sortino | media(r - rf) / radice(media(min(r - rf, 0)^2)) x radice di 252 |
| Massimo calo | minimo di L_t / max(L_0..L_t) - 1, con picco, minimo e data di recupero |
| Jarque-Bera | JB = n/6 x (S^2 + K^2/4), p = exp(-JB/2) |

Tasso privo di rischio giornaliero: (1 + tasso annuo effettivo)^(1/252) - 1, ultimo valore
pubblicato prima della seduta (al massimo 10 giorni prima). Treasury bill (DTB3, tasso di
sconto d): prezzo = 1 - d x 91/360, rendimento = (1/prezzo)^(365/91) - 1.

**Intervalli al 95%**: bootstrap stazionario (Politis e Romano 1994). Ogni ricampionamento
continua il blocco con probabilita' 1 - 1/b o salta a un giorno a caso; b = n^(1/3);
2.000 campioni; seme 20261207; percentili 2,5% e 97,5%.

**Sharpe di Lo (2002)**: SR_annuo = eta x SR_giornaliero, eta = 252 / radice(252 + 2 x
somma_k (252 - k) x rho_k) con rho_k autocorrelazioni fino a 10 ritardi; errore standard
= eta x radice((1 + SR^2/2) / n).

## 6. Regressioni a fattori

Codice: `backend/src/iip/engines/quant/factors.py`; fonte: `dal/adapters/french.py`.

r_titolo - RF = alfa + somma(beta_i x fattore_i) + errore, mensile, in USD.

- Mesi: rendimento dai livelli totali a fine mese; solo mesi conclusi e con un prezzo
  negli ultimi 6 giorni del mese. Titoli non in USD convertiti con i cambi BCE di fine mese.
- Modelli: CAPM (Mkt-RF), FF3 (+ SMB, HML), FF5 + momentum (+ RMW, CMA, Mom).
- Errori standard di Newey-West, pesi di Bartlett, ritardi floor(4 (T/100)^(2/9));
  p-value dalla t di Student con T - k - 1 gradi di liberta'.
- Alfa annuo = (1 + alfa mensile)^12 - 1.

## 7. Punteggi fattoriali trasversali

| Fattore | Valore grezzo ("piu' alto = meglio") |
| --- | --- |
| valore | utile netto TTM / capitalizzazione as-of |
| qualita' | ROIC dell'ultimo esercizio |
| momentum | rendimento totale da 252 a 21 sedute fa |
| bassa volatilita' | - volatilita' annua dell'ultimo anno |
| crescita | crescita dei ricavi dell'ultimo esercizio |

Taglio dei valori estremi ai percentili 1% e 99% (valori osservati, metodo "inverted CDF"),
z-score (media e deviazione campionaria) nel settore con almeno 5 titoli, altrimenti
sull'intero universo. Composito = media pesata dei fattori disponibili (pesi 0,25 / 0,25 /
0,20 / 0,15 / 0,15), assente se manca oltre meta' del peso.

## 8. Backtest (Fase 3.4, ADR 0016)

Codice: `backend/src/iip/engines/backtest/`; dal database: `analysis/backtest.py`.

**Momento della decisione.** Per la data di ribilanciamento T (ultima seduta della
settimana, del mese o del trimestre): inizio del giorno dopo T, ora di New York. La
strategia vede solo barre con data <= T e `known_at` <= quel momento, eventi societari e
di quotazione e cambi noti allora (`MarketView`, costruita dal motore).

**Universo.** Eventi di quotazione noti a T (`universe_as_of`, ADR 0005). Titolo senza
eventi noti: nell'universo se ha un prezzo noto negli ultimi 5 giorni feriali (dedotto).

**Ordini.** Per ogni titolo: obiettivo = peso x patrimonio a T; ordine = obiettivo -
posizione, in quote al prezzo di T, ridotto a 5% del controvalore medio di 20 sedute noto
a T; nessun ordine sotto l'1% del patrimonio (salvo chiusure). Esecuzione alla prima
seduta del calendario dopo T: all'apertura (movimento chiusura T -> apertura applicato
prima, apertura -> chiusura dopo), alla chiusura se l'apertura manca. Senza prezzo per 5
sedute l'ordine e' annullato e contato.

**Rendimenti realizzati** (conoscenza finale): fattore di prezzo 1 + r_prezzo (split
inclusi), dividendo/chiusura precedente accreditato in liquidita' alla data di stacco,
fattore intraday = chiusura / apertura. Liquidita' remunerata al tasso BCE AAA 3 mesi se
disponibile. Valori in euro al cambio BCE del giorno (l'ultimo entro 7 giorni).

**Costi per ordine** (controvalore A in euro):

| Voce | Formula |
| --- | --- |
| commissione | max(0,10% x A; 2,50) |
| mezzo spread | 5, 15 o 40 punti base x A, per controvalore medio >= 25 mln, >= 2 mln, altro o ignoto |
| imposta sulle transazioni (acquisti) | IT 0,12% (2013), 0,10% (2014-2025), 0,20% (dal 2026); FR 0,2% (dal 08/2012), 0,3% (dal 2017), 0,4% (dal 01/04/2025); ES 0,2% (dal 16/01/2021); paese = prefisso ISIN |
| imposta sulle plusvalenze (facoltativa) | 26% di (incasso - costi - costo fiscale), minusvalenze compensabili per 4 anni; 26% dei dividendi |

**Uscite dal listino.** Ultimo evento noto (alla fine) di tipo cessazione o scomparsa:
la posizione e' liquidata alla data dell'evento a valore x (1 + rendimento di uscita),
-30% di base (Shumway 1997), ripetuto con 0% e -100%.

**Sviluppo, walk-forward, cassaforte.** Sedute divise 80/20. Sullo sviluppo ogni
configurazione della griglia e' simulata per intero. Finestre: stima dall'inizio fino a
S (12, 18, ... mesi), embargo di un periodo di ribilanciamento, prova di M mesi; a ogni
finestra si sceglie la configurazione con lo Sharpe migliore in stima e se ne prendono i
rendimenti di prova. Configurazione finale = Sharpe migliore sull'intero sviluppo; la
cassaforte la prova con un portafoglio nuovo, una sola volta.

**Benchmark.** Compra e tieni dell'indice o ETF indicato, dalla prima data in cui ha
prezzi, con gli stessi costi.

## 9. Prove multiple

Sharpe per periodo SR = media / deviazione dei rendimenti giornalieri.

- Soglia (massimo atteso di N prove senza capacita'): SR0 = sqrt(V) x ((1 - g) x
  Phi^-1(1 - 1/N) + g x Phi^-1(1 - 1/(N e))), g = 0,5772 (Eulero-Mascheroni), V =
  varianza degli Sharpe delle prove. N = prove di questa esecuzione + prove registrate in
  `calc_run` per lo stesso `nome`.
- Sharpe deflazionato = Phi((SR - SR0) x sqrt(T - 1) / sqrt(1 - asimmetria x SR +
  (curtosi - 1) / 4 x SR^2)), curtosi non in eccesso (Bailey e Lopez de Prado 2014). Con
  SR0 = 0 e' lo Sharpe probabilistico (riportato anche lui).
- Probabilita' di sovradattamento (CSCV, Bailey, Borwein, Lopez de Prado e Zhu 2017): la
  matrice giorni x configurazioni si divide in 16 blocchi contigui; per ognuna delle
  12.870 scelte di 8 blocchi come stima si prende la configurazione migliore in stima, il
  suo rango relativo omega fuori stima e logit = ln(omega / (1 - omega)); PBO = quota di
  logit <= 0. Serve una griglia di almeno 2 configurazioni e almeno 128 giorni.

## 10. Screener (Fase 3.5, ADR 0017)

Regole in JSON (`config/screener_esempio.json`), applicate ai titoli della watchlist con
i soli dati noti alla data dello screen.

- **Campi** (catalogo completo: `GET /api/v1/screener/fields` o la pagina "Screener"):
  dimensione e liquidita' (`capitalizzazione`, `volume_medio`, in euro con cambio BCE
  as-of); tecnica (`rsi_14`, `adx_14`, `prezzo_su_sma200`, `sma50_su_sma200`,
  `distanza_massimo_52s`, `volatilita_60`); rendimento (`momentum_12_1` = rendimento da
  12 a 1 mese fa, `forza_relativa_52s`); bilancio (`roic`, `roe`, margini,
  `crescita_ricavi`, leva, `copertura_interessi`, `current_ratio`); prezzo (`pe`,
  `p_fcf`, `rendimento_utili`, `rendimento_fcf`, `sconto_dcf` = valore DCF Base
  dell'ultima valutazione salvata / prezzo - 1, `rendimento_utili_vs_storia` =
  rendimento degli utili attuale / mediana ai 5 ultimi fine esercizio - 1, almeno 3);
  punteggi.
- **Unita'**: euro `EUR`, `mln EUR`, `mld EUR`; percentuali `%` o `frazione` (10 % =
  0,10 frazione); multipli `x`. Obbligatoria per euro e percentuali.
- **Esiti**: passa / non passa (con il filtro e il valore) / non valutabile (con il dato
  mancante e il motivo, o confidenza sotto la minima). Un indicatore tecnico ancora in
  assestamento conta come mancante.
- **Confidenza della riga** = minimo della qualita' dei dati usati (filtri e punteggi
  con peso): qualita' della serie prezzi (sezione 1); bilancio oltre 15 mesi o DCF oltre
  180 giorni -> 0,8.
- **Punteggi** (z-score nel settore, minimo 5 titoli, altrimenti intero universo; poi
  media delle componenti):
  - qualita': ROIC, stabilita' dei margini operativi (-deviazione standard, ultimi
    esercizi, almeno 3), leva inversa (-debito netto/EBITDA);
  - convenienza del prezzo: rendimento utili, rendimento FCF, sconto DCF, rendimento
    utili rispetto alla propria storia;
  - momentum: `momentum_12_1`; bassa volatilita': -volatilita' a 60 sedute;
    crescita: crescita dei ricavi.
- **Composito** = media pesata dei punteggi con i pesi dello screen (default qualita'
  0,4, convenienza 0,3, momentum 0,3, normalizzati a somma 1); manca se e' disponibile
  meta' del peso o meno. I titoli che passano sono ordinati per composito.
