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
| fonte | punteggio di `METHODOLOGY-dati.md` (natura observed; concordanza 2 se almeno meta' dei giorni e' confermata da un'altra fonte) |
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
