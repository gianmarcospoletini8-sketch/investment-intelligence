# Metodologia: fondamentali e valutazione (Fase 1)

> Strumento di ricerca. I valori sono la conseguenza di ipotesi esplicite, non prezzi obiettivo
> e non consulenza finanziaria.

## 1. Bilanci normalizzati
- Ingresso: fatti noti alla data `as_of` (vista as-of). Un bilancio depositato dopo `as_of`,
  o una riesposizione successiva, non e' visibile.
- Esercizio: periodo annuale che termina alla data di chiusura; stato patrimoniale alla stessa data.
- Voci derivate (natura `derived`): utile lordo (se non riportato) = ricavi - costo del venduto;
  EBITDA = risultato operativo + ammortamenti; free cash flow = flusso operativo - capex;
  debito totale = debito a breve + debito a lungo; debito netto = debito totale - liquidita';
  patrimonio totale (se non riportato) = patrimonio della capogruppo + minoranze.
- Nomi delle voci: ogni azienda usa etichette XBRL un po' diverse; la mappa in
  `engines/fundamentals/concepts.py` prova piu' nomi in ordine (es. ammortamenti = `Depreciation`
  + `AmortizationOfIntangibleAssets` per Microsoft e Alphabet; la rettifica del rendiconto
  finanziario per ASML; liquidita' comprensiva della cassa vincolata se l'azienda riporta solo
  quel totale, come Procter & Gamble e Chevron).
- Unica stima nei bilanci (natura `estimate`, con nota): se l'utile operativo non e' riportato
  (es. Exxon, Chevron, ConocoPhillips, che non hanno quella riga) si usa utile ante imposte +
  interessi passivi. Include i proventi da partecipazioni e gli altri proventi non operativi,
  quindi ROIC ed EBITDA di queste aziende vanno letti come approssimati.
- Controlli: segni anomali (es. capex negativo), attivo diverso da passivo + patrimonio oltre l'1%,
  versioni discordanti dello stesso dato, valute escluse. Sono avvisi, i dati non vengono corretti.

## 2. Indici
| Indice | Formula | Vuoto quando |
| --- | --- | --- |
| Margini lordo, operativo, EBITDA, netto, FCF | voce / ricavi | ricavi non positivi |
| ROE | utile netto / media patrimonio capogruppo | manca l'anno precedente; patrimonio negativo |
| ROA | utile netto / media totale attivo | manca l'anno precedente |
| Aliquota effettiva | imposte / utile ante imposte | utile ante imposte non positivo; fuori 0-75% (oltre il 50% e' normale nel petrolio e gas) |
| ROIC | risultato operativo * (1 - aliquota effettiva) / media(patrimonio + debito netto) | come sopra |
| Current ratio | attivo corrente / passivo corrente | |
| Debito / patrimonio | debito totale / patrimonio capogruppo | patrimonio negativo |
| Debito netto / EBITDA | | EBITDA non positivo |
| Copertura interessi | risultato operativo / oneri finanziari | |
| Payout | dividendi pagati / utile netto | utile non positivo |
| Crescita ricavi, EPS | anno / anno precedente - 1 | esercizi non consecutivi; base non positiva |

## 3. Costo del capitale
- Costo del capitale proprio (CAPM) = tasso privo di rischio + beta * premio per il rischio
  azionario (+ premio paese facoltativo).
- Beta da regressione dei rendimenti sull'indice (almeno 24 osservazioni) e beta rettificato di
  Blume = 2/3 beta + 1/3. I rendimenti vanno calcolati su prezzi rettificati in modo omogeneo.
- WACC con pesi di mercato per il capitale proprio e valore contabile per il debito
  (approssimazione dichiarata nei risultati).

## 4. DCF
- Per ogni anno: ricavi * (1 + crescita); EBIT = ricavi * margine; NOPAT = EBIT * (1 - aliquota)
  (nessuno scudo fiscale sulle perdite); reinvestimento = aumento dei ricavi / (ricavi su capitale);
  FCFF = NOPAT - reinvestimento. Sconto al WACC, convenzione di meta' anno predefinita.
- Valore terminale: FCFF(n+1) / (WACC - g), con FCFF(n+1) = NOPAT(n+1) * (1 - g / ROIC terminale).
  Vincoli: g almeno 0,5 punti sotto il WACC. Avvisi: g oltre il 4%, valore terminale oltre il 75%.
- ROIC terminale negli scenari predefiniti (ADR 0012): WACC + quota del vantaggio storico
  (ROIC mediano - WACC), 0% Bear, 50% Base, 75% Bull, tetto 50%; = WACC se manca lo storico
  o se e' sotto il WACC.
- Valore del capitale = valore d'impresa - debito netto - minoranze - altri debiti scelti.
- Scenari Bear/Base/Bull su 10 anni (crescita di partenza per 3 anni, poi in calo lineare fino
  alla terminale), tabella di sensitivita' WACC x g, DCF inverso: crescita costante dei ricavi,
  margine costante e WACC che, uno alla volta, giustificano il prezzo di mercato (riquadro
  "cosa sta assumendo il mercato").
- Crescita di partenza e margine degli scenari: media tra valore storico e ultimo esercizio.
- Premio per il rischio azionario: ipotesi modificabile a ogni calcolo (2-10%); riferimento:
  premio implicito mensile di A. Damodaran (NYU Stern).
- Valori storici di riferimento (mediane degli ultimi 5 esercizi: margine, aliquota, ricavi su
  capitale, ROIC; crescita composta dei ricavi) per ancorare le ipotesi: sono dati, non previsioni.

## 5. Dati di mercato (ADR 0008)
| Input | Fonte | Natura | Se manca |
| --- | --- | --- | --- |
| Prezzo | ultima chiusura validata nota alla data | observed (derived se convertito) | la valutazione si ferma |
| Cambio | BCE, tasso di riferimento noto alla data | official | la valutazione si ferma |
| Tasso privo di rischio | USD: FRED DGS10; EUR: BCE curva AAA 10 anni; in rendimento annuo effettivo | derived da dato ufficiale | la valutazione si ferma |
| Beta | regressione settimanale 2 anni sull'indice, Blume | derived | 1,0 come ipotesi, con avviso |
| Costo del debito | oneri finanziari / debito medio, se tra rf e rf + 15% | derived | rf + 2% come ipotesi |
| Aliquota | mediana storica effettiva | derived | 25% come ipotesi |
| Premio per il rischio azionario | impostazione `IIP_EQUITY_RISK_PREMIUM` (5%) | assumption | |
| Capitalizzazione | prezzo x azioni diluite dell'ultimo bilancio | derived | |

Conversioni dei tassi: capitalizzazione continua r -> e^r - 1; Treasury (semestrale) y -> (1 + y/2)^2 - 1.

Scenari di partenza: crescita dei ricavi dalla crescita composta storica (limitata a -5%/+25%)
fino alla crescita terminale = min(rf, 2,5%) in 5 anni; margine = mediana storica; ricavi su
capitale = mediana storica (0,5-5) o 1,5. Bear: crescita -5 punti, margine x0,8, WACC +1 punto.
Bull: crescita +5 punti, margine x1,15, WACC -0,5 punti. Probabilita' 25/50/25.

## 6. Multipli comparabili (ADR 0009)
| Multiplo | Formula | Vuoto quando |
| --- | --- | --- |
| P/E | capitalizzazione / utile netto | utile non positivo |
| P/B | capitalizzazione / patrimonio della capogruppo | patrimonio non positivo |
| P/FCF | capitalizzazione / free cash flow | FCF non positivo |
| EV/EBITDA | (capitalizzazione + debito netto + minoranze) / EBITDA | EBITDA non positivo; manca il debito netto |
| EV/ricavi | come sopra / ricavi | |

Capitalizzazione = prezzo (nella valuta del bilancio) x azioni diluite dell'esercizio.
Statistiche dei concorrenti: primo quartile, mediana, terzo quartile (almeno 3 valori).
Valore implicito per azione = grandezza del titolo x multiplo (- debito netto - minoranze per
i multipli sull'EV) / azioni.

## 7. Modello dei dividendi
- Gordon: D0 (1 + g) / (ke - g). Due stadi: dividendi del primo stadio scontati + valore di
  Gordon alla fine del primo stadio. Modello H: D0 [(1 + gL) + H (gS - gL)] / (ke - gL).
- Vincolo: ke - g almeno 0,5 punti. Crescita sostenibile = ROE x (1 - payout).

## 8. Somma delle parti
Valore lordo = somma dei segmenti (grandezza x multiplo, oppure valore dato); valore del capitale
= lordo x (1 - sconto holding) - debito netto - minoranze - altri aggiustamenti.
