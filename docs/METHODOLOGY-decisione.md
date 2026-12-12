# Metodologia: scheda decisionale (Fase 5)

La scheda decisionale riassume per ogni titolo qualita' dell'azienda, prezzo e rischio,
e dice a che prezzo la situazione diventa interessante. Descrive una situazione con
ipotesi esplicite: non e' un ordine di acquisto o di vendita ne' consulenza finanziaria.
Decisione tecnica: [ADR 0025](adr/0025-scheda-decisionale.md).

## 1. Da dove vengono i numeri
Tutti i dati sono quelli noti alla data della scheda (vista as-of).

| Parte della scheda | Calcolo | Riferimento |
| --- | --- | --- |
| Valori Bear / Base / Bull | DCF FCFF a 10 anni con scenari predefiniti | METHODOLOGY-valutazione.md, ADR 0008 e 0012 |
| Valore dai multipli | mediana dei valori impliciti (P/E, EV/EBITDA, ...) alla mediana dei concorrenti; Q1 e Q3 come Bear e Bull | ADR 0009 |
| Qualita', prezzo, contesto | punteggi z dello screener nel settore | METHODOLOGY-quant.md sez. 10, ADR 0017 |
| Rischio | punteggio z di volatilita' a un anno, perdita massima storica, beta (2 anni, settimanale) e leva | questo documento, sez. 3 |
| Qualita' dei dati | qualita' della serie dei prezzi e del bilancio | ADR 0013, 0017, 0018 |

## 2. Pilastri
Punteggio 0-100 = 100 x Phi(z), dove Phi e' la funzione di ripartizione della normale
standard e z il punteggio del titolo nel suo settore (con almeno 5 titoli, altrimenti
nell'intera watchlist). 50 = nella media; 84 = una deviazione standard sopra.

- Qualita': alta da 60, media da 40, bassa sotto. Se il ROIC dell'ultimo esercizio e'
  sotto il WACC la qualita' e' bassa qualunque sia il punteggio: l'azienda non rende il
  costo del capitale. Il confronto con il settore e' poi ancorato al rendimento
  assoluto: se il ROIC supera il WACC di almeno 25 punti la qualita' e' alta; se lo
  supera di almeno 10 punti non scende sotto media. Serve perche' in un settore di soli
  5-6 titoli eccellenti uno di loro risulta "sotto la media" pur creando molto valore
  (es. MSFT, NVDA, PEP). La scheda dice quando l'ancora cambia il livello relativo.
- Prezzo: quanto e' conveniente rispetto ai concorrenti e alla propria storia.
- Rischio: un punteggio alto vuol dire rischio basso.
- Contesto: andamento degli ultimi 12 mesi escluso l'ultimo; solo informativo.

## 3. Misure di rischio del titolo
Su livelli di rendimento totale (dividendi reinvestiti, split rettificati) degli ultimi
10 anni disponibili:
- volatilita' a un anno: deviazione standard dei rendimenti giornalieri delle ultime 252
  sedute x radice di 252 (servono almeno 120 sedute);
- perdita massima: il calo peggiore da un massimo precedente;
- calo peggiore su 12 mesi: il minimo di livello(t) / livello(t - 252) - 1 (servira'
  alla dimensione della posizione, passo 5.2).

## 4. Prezzo di ingresso e zone
Prezzo di ingresso = Base x (1 - margine di sicurezza).

| Condizione | Margine |
| --- | --- |
| Qualita' alta / media / bassa | 20% / 30% / 40% |
| Qualita' non nota | 40% |
| Bull oltre il doppio del Bear (o Bear non positivo) | +5 punti |
| DCF e multipli distanti oltre il 40% | +5 punti |

Zone: sotto il Bear; zona di ingresso (fino al prezzo di ingresso); sconto modesto (fino
al Base); prezzo pieno (fino al Bull); sopra il Bull. Se il prezzo di ingresso e' sotto il
Bear, la zona di ingresso coincide con "sotto il Bear".

## 5. Giudizio

| Qualita' / prezzo | Sotto il Bear o zona di ingresso | Sconto modesto | Prezzo pieno o sopra il Bull |
| --- | --- | --- | --- |
| Alta | Qualita' a prezzo interessante | Qualita', prezzo da attendere | Qualita' cara |
| Media | Interessante con cautela | Da seguire | Cara |
| Bassa | Economica ma fragile | Poco interessante | Da evitare a questo prezzo |

"Non valutabile" quando manca il valore di riferimento o la qualita', o quando la
confidenza e' sotto 0,30; la scheda dice perche'.

## 6. Confidenza
Confidenza = min(qualita' dei prezzi, qualita' del bilancio), moltiplicata per 0,85 per
ciascuna di queste condizioni: DCF e multipli distanti oltre il 40%; Bull oltre il doppio
del Bear; valore preso dai multipli perche' il DCF non e' utilizzabile. La qualita' dei
prezzi e' gia' ridotta per una sola fonte (tipico dei titoli europei, circa 0,39); quella
del bilancio e' 0,8 se l'ultimo esercizio ha piu' di 15 mesi. Livelli: alta da 0,75,
media da 0,50, bassa sotto. L'AI non potra' mai dichiarare una confidenza piu' alta.

## 7. Storico e scomposizione delle variazioni
Ogni scheda si salva solo se qualcosa e' cambiato rispetto all'ultima. Quando il valore
Base cambia di almeno lo 0,5% tra due schede calcolate con il DCF, la variazione si
scompone ricalcolando il DCF Base e sostituendo, in quest'ordine, un gruppo alla volta:
1. dati di partenza (ricavi, debito netto, azioni dell'ultimo bilancio);
2. crescita dei ricavi;
3. margine operativo;
4. WACC (tasso privo di rischio, beta, premio per il rischio, costo del debito);
5. altre ipotesi (crescita e ROIC terminali, ricavi su capitale, aliquota).

La somma dei contributi e' esattamente la variazione totale. Limite noto: con un ordine
diverso i contributi dei singoli gruppi cambierebbero un poco, perche' gli effetti non
sono indipendenti. Il prezzo che si muove non cambia il valore: cambia la distanza.

## 8. Watchlist operativa e checklist (Fase 5.2, ADR 0026)
**Prezzo di ingresso tuo.** Lo scrivi nella pagina "Operativa" o con
`iip ingresso TITOLO PREZZO`, nella valuta di quotazione. Vale il tuo; quello calcolato
resta visibile. Distanza = prezzo / ingresso - 1 (negativa = sotto l'ingresso).

**Quanto comprare.** Peso = rischio accettato / perdita plausibile.

| Voce | Regola |
|---|---|
| Rischio accettato | 2% del capitale di riferimento (10.000 EUR) |
| Perdita plausibile | calo peggiore su 12 mesi nella storia disponibile, mai sotto il 25%; 50% con meno di un anno di storia |
| Tetti | 10% per titolo, 30% per settore, contando quanto hai gia' |
| Azioni | intere, con il prezzo convertito in euro al cambio BCE |

Esempio: rischio 2% e calo peggiore 40% danno il 5% (500 EUR su 10.000): se il calo si
ripete perdi 200 EUR, il 2% del capitale.

**Checklist prima di comprare.** Controlli automatici sull'ultima scheda (valutabile;
prezzo entro il prezzo di ingresso, "attenzione" se tra ingresso e Base; qualita' e
confidenza almeno medie; prezzo di al massimo 7 giorni; importo entro il suggerito,
"attenzione" fino a 1,5 volte; tetti; calo oltre il 30% negli ultimi 12 mesi) e sei
risposte tue (tesi di almeno 20 caratteri, condizione di uscita, capisci l'azienda,
reggi il calo plausibile, nessuna fretta, hai letto la tesi contraria). Esito: pronto se
tutto e' ok, con riserve se ci sono solo attenzioni, non pronto altrimenti. Salvata, non
si modifica piu'.

## 9. Avvisi notturni (Fase 5.3, ADR 0027)
Dopo le schede, ogni notte, un solo messaggio Telegram e solo se c'e' qualcosa di nuovo.

| Avviso | Quando |
|---|---|
| Zona di ingresso | il titolo entra (o esce) da "sotto il Bear o zona di ingresso" |
| Il tuo prezzo di ingresso | il prezzo scende sotto il prezzo scritto da te (o risale sopra) |
| Giudizio | il giudizio sintetico cambia |
| Valore Base | cambia di oltre il 10% con lo stesso metodo; si indica la causa principale |
| Correlazione | correlazione a 60 giorni lontana almeno 0,30 da quella a 2 anni, test di Fisher p < 0,01 |

Si confrontano solo schede consecutive calcolate con la stessa versione del modello e
salvate da meno di 3 giorni. Lo stesso evento non si invia mai due volte; lo stesso tipo
di avviso sullo stesso titolo non si ripete per 7 giorni. Il test di Fisher confronta
atanh(r60) e atanh(r504) con errore sqrt(1/57 + 1/501): le finestre si sovrappongono,
quindi e' prudente. Con la 5.4 si aggiungono il rischio del portafoglio simulato e le
revisioni del diario scadute (sezione 10).

## 10. Diario e portafoglio simulato (Fase 5.4, ADR 0028)
**Portafoglio simulato.** Parte da 10.000 EUR (`IIP_PAPER_CAPITAL_EUR`) e da oggi. Un
ordine scritto il giorno D si esegue all'apertura della prima seduta dopo D, con i costi
del backtest (commissione 0,10%, minimo 2,50 EUR, mezzo spread, imposta IT/FR/ES). Le
posizioni sono tenute in livelli di rendimento totale, quindi frazionamenti e dividendi
reinvestiti sono gia' compresi. Il confronto e' con 60% SPY + 40% EXSA in EUR comprati con
lo stesso capitale alla stessa seduta. Il rischio e' il VaR storico 97,5% a 1 giorno con i
pesi di oggi sugli ultimi 504 giorni; sopra il 2% arriva un avviso.

**Diario.** Ogni decisione (compro, non compro, aspetto, vendo) salva tesi, condizione di
uscita, prezzo e scheda del giorno. A 3, 6 e 12 mesi si confronta il rendimento totale del
titolo con il benchmark nello stesso periodo:

| Decisione | A favore se il titolo... | Contro se... |
|---|---|---|
| Compro | batte il benchmark di oltre 2 punti | fa peggio di oltre 2 punti |
| Non compro, aspetto, vendo | fa peggio di oltre 2 punti | batte il benchmark di oltre 2 punti |

Entro 2 punti l'esito e' neutro. Nulla si modifica: le correzioni sono nuove righe.

## 11. Azione e scaglioni (ADR 0030)

Dalla scheda la piattaforma ricava un'azione, con regole fisse:

| Azione | Quando |
|---|---|
| Non valutabile | scheda non valutabile o senza prezzo di ingresso |
| Vendi o riduci | solo se il titolo e' nel portafoglio simulato e il prezzo e' sopra il Bull, oppure la qualita' e' bassa e il prezzo e' sopra il Base |
| Compra a scaglioni | prezzo al prezzo di ingresso o sotto, qualita' non bassa, confidenza non bassa |
| Verifica | prezzo sotto l'ingresso ma qualita' o confidenza basse, oppure prezzo entro il 10% sopra l'ingresso |
| Non comprare | tutti gli altri casi |

La posizione prevista (sezione 8) si compra in quattro scaglioni sotto il prezzo di
ingresso I:

- **passo** tra uno scaglione e l'altro = volatilita' annua / 3, fra 5% e 15% (10% se la
  volatilita' non e' nota);
- **quote** secondo la qualita': alta 35/25/20/20, media 25/25/25/25, bassa 15/20/30/35;
- lo scaglione che comincia sotto il Bear e' segnalato;
- almeno **21 giorni** tra un acquisto simulato e il successivo dello stesso titolo.

Esempio: I = 100, volatilita' 30% (passo 10%), qualita' alta: 35% fra 100 e 90, 25% fra 90 e
80, 20% fra 80 e 70, 20% sotto 70. Uno scaglione e' raggiunto quando il prezzo e' al suo
limite superiore o sotto.

Il commento AI riceve azione e scaglioni come evidenze: puo' confermare l'azione o sceglierne
una piu' prudente, mai una piu' aggressiva (un controllo la riporta a quella della
piattaforma e lo segnala).

## 12. Taratura storica (ADR 0031)

Pagina Taratura o `iip taratura --anni 5`: le schede si rigiocano a fine mese con i soli
dati noti allora (nulla viene salvato tranne il riepilogo). Per ogni scheda: azione del
piano, distanza dall'ingresso, rendimento a 12 mesi e differenza con l'indice del titolo.
Il riepilogo dice quante volte sarebbe uscito "compra", quanto stava di solito il prezzo
sopra l'ingresso, come sono andate le schede per azione e cosa sarebbe successo con un
ingresso piu' alto di 10-40 punti. Se la correlazione di Spearman tra distanza e
rendimento in eccesso e' negativa e significativa, la distanza dall'ingresso ha
funzionato come segnale.

La taratura confronta anche tre segnali alternativi con le regole di oggi (ADR 0031,
aggiornamento): "Economico rispetto alla sua storia" (rendimento degli utili e del flusso
di cassa nel 20% piu' alto dei mesi precedenti), "Utili medi del ciclo" (utili medi dei 3-7
anni precedenti almeno il 6% del prezzo) e "Qualita' e andamento" (qualita' da 60, andamento
a 12 mesi positivo, prezzo sopra la media a 200 giorni). Il migliore deve battere la media
in entrambe le meta' del periodo con almeno 30 esiti.

Limiti: universo di oggi, mesi sovrapposti (12 mesi in avanti), pochi titoli: indizi, non
prove.

## 12b. Strategie alternative (ADR 0033)

Con l'universo storico la taratura simula anche sei strategie a pesi, senza segnali di
acquisto: momentum (20 titoli piu' forti a fine trimestre), qualita' + momentum, rotazione
fra gli ETF (3 piu' forti, IEF se il trend a 12 mesi e' negativo), multifattore (40 titoli
con la media piu' alta di qualita', valore e momentum) e le versioni nucleo +
satellite (70% S&P 500). Regole fissate prima di vedere i risultati; promossa solo una
strategia che batte l'S&P 500 in entrambe le meta' del periodo.

## 13. Limiti
- I punteggi sono relativi alla watchlist: con pochi titoli per settore il confronto e'
  fragile e la scheda dice con chi e' stato fatto.
- Il valore dipende dalle ipotesi degli scenari: e' un punto di partenza, non un prezzo
  obiettivo.
- Banche e assicurazioni non hanno un DCF sui ricavi adatto: si usano i multipli.
- Poche revisioni non dicono se si decide bene: un esito a 3 mesi e' quasi tutto rumore.

### Simulazione con 10.000 euro

Ogni segnale guida un portafoglio da 10.000 euro che parte in liquidita': a fine mese compra
il 2,5% del portafoglio per ogni titolo segnalato (massimo 10% per titolo), esegue al prezzo
di qualche giorno dopo, rivende dopo 12 mesi, paga 0,10% (minimo 2,50 euro) per ordine. Tutto
in euro (cambio BCE), dividendi reinvestiti, niente tasse. Si confronta, separatamente, con
S&P 500 (ETF SPY) e FTSE All-World (ETF VWRL) e con la watchlist a pesi uguali, comprati
all'inizio e tenuti. La pagina Taratura
mostra il grafico del valore nel tempo e, per ognuno, rendimento annuo, calo massimo, costi e
liquidita' media. Il segnale che resta spesso in liquidita' perde contro l'indice anche se i
suoi acquisti sono buoni: la tabella lo mostra con la colonna "Liquidita' media".

### Regole di vendita

La simulazione prova per ogni segnale quattro regole di vendita: dopo 12 mesi; quando il
segnale si spegne, con un margine (ciclo: oltre circa 25 volte gli utili medi, acquisto a
17); quando il prezzo supera il valore Bull; a -25% dal massimo raggiunto dopo l'acquisto.
Per ogni combinazione: rendimento annualizzato, calo massimo e possesso medio. La regola
migliore si sceglie guardando insieme rendimento e calo massimo, non solo il primo.

### Soldi non usati nell'indice

Ogni combinazione si simula con i soldi non usati in tre modi: fermi in liquidita' (che rende
il tasso BCE a 3 mesi), sempre nell'ETF mondiale (VWRL, o SPY se VWRL non ha la storia), oppure
nel modello ETF: ogni mese i 3 ETF migliori fra VWRL, SPY, EXSA, QQQ ed EEM per andamento 12-1,
sconto sulla media a 3 anni e volatilita', pesati per rischio (massimo 60%), con filtro di
tendenza a 10 mesi e ribilanciamento solo oltre 5 punti. I segnali decidono solo quali titoli
pesare di piu'.
Cosi' si vede se un segnale aggiunge qualcosa rispetto all'indice, non rispetto alla
liquidita' ferma.

### Valori fuori scala

Se il valore Base di un metodo e' oltre 10 volte il prezzo o sotto un decimo, quel metodo si
scarta (motivo scritto nella scheda): e' quasi sempre un errore nei dati.

### Varianti del modello ETF (modello 1.1)

Tre modi di investire i soldi non usati, fissati prima di vedere i risultati e confrontati
anche da soli (senza titoli): il modello completo; lo stesso senza filtro di tendenza
(sempre tutto investito); la forza relativa (ogni mese i 2 ETF con l'andamento a 12 mesi,
escluso l'ultimo, piu' alto, a pesi uguali). ETF candidati: VWRL, SPY, IWDA, EXSA, QQQ, EEM,
IWM, IEF, GLD (quelli con prezzi). Ogni risultato mostra anche il rendimento annualizzato
nelle due meta' del periodo: una regola che funziona solo in una meta' non e' affidabile.

### Universo storico (ADR 0032)

Con `iip taratura --storico` (o la casella nella pagina Taratura) l'universo non e' piu' la
watchlist di oggi. A ogni fine mese entrano anche i titoli di un campione fisso di 300 ex
e attuali componenti dell'S&P 500 (scelti dal 2010 con un'impronta del ticker, quindi
senza guardare i rendimenti) che quel giorno erano nell'indice: chi e' entrato dopo non
c'e', chi e' uscito o fallito c'e' fino all'uscita. Un titolo uscito dalla borsa prima dei
12 mesi vale fino all'ultimo prezzo. Gli ETF dell'elenco `config/storico/etf.json` (113)
sono candidati del modello ETF accanto ai 9 di base. Il portafoglio a pesi uguali usa solo
i titoli presenti alla prima data. Il periodo arriva a 16 anni (bilanci XBRL dal 2009).

Limite dichiarato: i titoli del campione senza prezzi gratuiti, senza societa' SEC trovata
o senza bilanci XBRL restano fuori; per ogni mese il risultato riporta quanti erano
nell'indice e quanti sono stati esclusi.
