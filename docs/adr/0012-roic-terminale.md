# ADR 0012: ROIC terminale che conserva parte del vantaggio storico

- Stato: accettata (7 dicembre 2026)
- Sostituisce in parte: ADR 0007 (ROIC terminale predefinito = WACC) e ADR 0008 (scenari)

## Contesto
Nel valore terminale il flusso dell'anno n+1 e' NOPAT * (1 - g / ROIC terminale). Con
ROIC terminale = WACC la crescita oltre l'orizzonte non crea valore e il reinvestimento
assorbe g/WACC del NOPAT (circa il 25% con g 2,5% e WACC 10%). La prima valutazione reale
di Apple (ROIC storico circa 90%) ha dato un valore Base pari a meno di un terzo del prezzo:
l'ipotesi tratta un'azienda con un vantaggio competitivo duraturo come una qualsiasi.

## Decisione
Il ROIC terminale degli scenari predefiniti parte dal WACC e conserva una quota del
vantaggio storico (ROIC mediano degli ultimi esercizi - WACC):
- Bear: 0% (ROIC terminale = WACC, la vecchia regola prudente);
- Base: 50%;
- Bull: 75%;
- tetto al 50%; senza ROIC storico, o se e' sotto il WACC, resta uguale al WACC.

Il ROIC storico e' la mediana di NOPAT / media(patrimonio + debito netto), con l'aliquota
effettiva dell'anno (come l'indice ROIC della tabella dei bilanci). Il valore scelto e il
motivo sono scritti nella motivazione di ogni scenario, salvati nel calcolo, mostrati nella
tabella degli scenari e passati all'analista AI come ipotesi.

## Conseguenze
- Le aziende con rendimenti alti e stabili non vengono piu' penalizzate dal solo valore
  terminale; lo scenario Bear mantiene l'ipotesi prudente.
- Il capitale investito contabile puo' essere molto basso (riacquisti di azioni): per
  questo il tetto al 50% e la quota mantenuta inferiore al 100%.
- I calcoli salvati prima di questa decisione non hanno il campo: si leggono come ROIC
  terminale = WACC, cioe' l'ipotesi con cui erano stati fatti.

## Aggiornamento (7 dicembre 2026): scenari predefiniti v2
Dopo il ROIC terminale, il valore Base di Apple restava circa un terzo del prezzo. Oltre
a quello che il mercato sconta, tre scelte del modello erano deboli e sono cambiate
(versione del modello `dcf_fcff` 2):
- orizzonte esplicito di 10 anni invece di 5: crescita di partenza per 3 anni, poi in calo
  lineare fino alla crescita terminale nel decimo anno;
- crescita di partenza = media tra crescita composta storica e crescita dell'ultimo anno;
  margine = media tra mediana storica e ultimo esercizio. Gli anni recenti pesano di piu',
  senza affidarsi a un solo anno;
- premio per il rischio azionario modificabile a ogni calcolo dalla pagina (2-10%), con
  il riferimento al premio implicito mensile di A. Damodaran; resta un'ipotesi etichettata.
Nuovo riquadro "cosa sta assumendo il mercato": crescita costante, margine costante e WACC
che, una ipotesi alla volta nello scenario Base, riportano il valore al prezzo. Non si
tarano le ipotesi sul prezzo: si mostra la distanza tra le due.
