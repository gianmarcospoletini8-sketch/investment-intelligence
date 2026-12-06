# ADR 0007: bilanci normalizzati e motori di valutazione

- Stato: accettata (6 dicembre 2026)

## Contesto
La Fase 1 deve trasformare i fatti XBRL (SEC per gli USA, ESEF per l'Europa) in bilanci
confrontabili e calcolare indici e valutazioni senza inventare dati e senza look-ahead.

## Decisione
- Nuovo livello `iip.engines`: funzioni pure che ricevono dati gia' letti e restituiscono
  risultati tracciabili. Non importano `db`, `api`, `jobs` ne' gli adapter del DAL
  (test di architettura). La lettura dal database avviene fuori (`Repository.subject_facts_as_of`).
- **Schema canonico unico** per US-GAAP e IFRS (`engines/fundamentals/concepts.py`): ogni voce
  ha candidati in ordine di preferenza; un candidato puo' essere una somma di concetti
  (es. debito a breve). Ogni voce ricorda i concetti e i depositi usati.
- **Solo esercizi annuali** in questa fase (periodi di 350-380 giorni, anche 52/53 settimane).
  I trimestri e i dati degli ultimi dodici mesi arrivano con la Fase 3: la SEC non pubblica
  il quarto trimestre separato e va ricostruito, con regole proprie.
- **Una valuta di bilancio**: quella prevalente nelle voci principali. I fatti in altre
  valute sono esclusi e segnalati, mai convertiti in silenzio.
- **Nessun valore stimato**: una voce mancante resta assente; gli indici che ne dipendono
  restano vuoti con il motivo. Le componenti assenti di una somma sono dichiarate nella nota.
- Debito netto **esclusi i leasing** (confrontabilita' US-GAAP/IFRS 16); i leasing restano
  una voce separata e si possono sottrarre nel DCF come "altri debiti".
- Valutazione in `float` (calcoli), bilanci in `Decimal` (dati). Ogni input della valutazione
  e' un `Input` con natura e fonte; le ipotesi hanno natura `assumption`.
- DCF su FCFF con reinvestimento da rapporto ricavi/capitale e valore terminale coerente:
  FCFF(n+1) = NOPAT(n+1) * (1 - g / ROIC terminale). Predefinito ROIC terminale = WACC.
- Scenari obbligatori Bear/Base/Bull; probabilita' facoltative ma, se date, per tutti.

## Conseguenze
I numeri sono verificabili fino al deposito. Alcuni indici saranno vuoti per emittenti che
usano concetti non in elenco: l'elenco si estende con i casi reali (prima prova sul computer
personale). Dettagli dei calcoli: [`METHODOLOGY-valutazione.md`](../METHODOLOGY-valutazione.md).
