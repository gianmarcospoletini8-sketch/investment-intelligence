# Metodologia quantitativa (Fase 3)

Formule e regole dei moduli quantitativi. Ogni sezione indica il codice e i test.

## 1. Serie as-of (Fase 3.1, ADR 0012)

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
