# ADR 0100 — Modalità "Strategie d'investimento": libreria di schede e dieci strategie nuove

- Stato: accettata
- Data: 2026-12-20
- Collegate: ADR 0032 (universo storico), 0033 (strategie alternative), 0043 (prove e Sharpe
  sgonfiato), 0055 (modalità guidate e promozione), 0091 (Copia i maestri)

## Contesto

L'utente ha chiesto una nuova modalità che spieghi in dettaglio le strategie d'investimento
che hanno battuto il mercato, o reso quanto lui con meno volatilità, e che da quelle basi
sviluppi strategie nuove per battere l'S&P 500 o renderne quanto con meno volatilità.

## Decisione

1. **Schede** in `config/strategie/*.md` (33 strategie + una guida + una scheda sulle nuove):
   Markdown con intestazione `---` (`id`, `titolo`, `famiglia`, `esito`, `prova`, `origine`,
   `autori`). Ogni scheda: in breve, regole, origine, cosa dice la ricerca (con fonte), quando
   non funziona, cosa fa la piattaforma. Solo numeri verificati su fonti pubblicate; le
   strategie famose ma deboli o non replicabili sono incluse e dette tali. `prova` elenca le
   righe della Taratura che la mettono alla prova. Stanno in `config` perché la cartella è già
   montata nel container dell'API: per correggerle basta modificare il file.
2. **Dieci strategie nuove** (strategie 2.0, `engines/decision/strategies_ext.py`), solo nella
   Taratura con l'universo storico, regole copiate dalla ricerca e fissate prima di qualsiasi
   risultato: 7 repliche (bassa volatilità, formula conservativa, formula magica, tendenza a 10
   mesi, momentum doppio, volatilità obiettivo 15%, parità di rischio) e 3 combinazioni
   (multifattore con filtro di tendenza, 50% bassa volatilità + 50% momentum doppio, 50%
   momentum + 50% bassa volatilità). Gli adattamenti ai dati gratuiti (volatilità a 12 mesi
   invece di 3 anni, valore al posto del rendimento per l'azionista, qualità della scheda al
   posto del ROIC di Greenblatt) sono scritti nel modulo e nelle schede. Volatilità dai prezzi
   giornalieri a rendimento totale già caricati; nessun download nuovo.
3. Le dieci strategie entrano fra i **candidati del satellite** (ADR 0055) con le stesse regole
   di promozione. Ogni strategia in più conta come prova: lo Sharpe sgonfiato diventa più
   severo, ed è voluto.
4. **Seconda prova "pari con meno rischio"** (`promotion._defensive`), che non decide il
   satellite: in entrambe le tarature (10 e 16 anni), in tutte e due le metà, al massimo 1 punto
   l'anno sotto l'S&P 500 e volatilità annua (dei valori di fine mese) al massimo l'85% di
   quella dell'indice. Soglie fissate prima dei risultati.
5. API `GET /api/v1/strategies` e `/strategies/{id}` (`analysis/strategy_library.py`), pagina
   `/strategie` (elenco per famiglia, filtro per esito, tabella delle nuove strategie) e
   `/strategie/[id]` (scheda completa con le prove). Markdown minimo senza HTML
   (`lib/markdown.ts`). Nessuna migrazione.

## Conseguenze

- Le tarature fatte prima di questa versione non hanno le righe nuove: servono una Taratura a
  10 e una a 16 anni con "Universo storico" per vedere gli esiti.
- Più righe nella Taratura (10 in più): qualche secondo di calcolo in più.
- Le schede citano studi con i loro numeri; i risultati sui dati dell'utente vengono solo dalla
  Taratura e sono mostrati accanto, mai mescolati.

## Correzioni dopo la prima taratura a 16 anni (2026-12-25)

- Cambi BCE, curva AAA e prezzi della watchlist (compresi SPY, IEF, GLD...) si scaricavano
  per 10 anni (`IIP_HISTORY_YEARS`): nella taratura a 16 anni i primi 6 anni restavano fermi a
  100.000 EUR e mancava la riga dell'S&P 500. Ora il valore predefinito è 17 anni; la taratura
  scrive `dati_incompleti` quando cambio, indice o liquidità iniziano dopo il primo mese, la
  pagina lo mostra e le prove (promozione, libreria) ignorano quelle tarature.
- Simulazione 2.5: una posizione nuova con peso sotto la banda (es. 0,75% a titolo nel 30% di
  40 titoli) non veniva mai comprata; ora entrate e uscite si fanno sempre.
- Strategie 2.1: la formula conservativa tiene 20 titoli (un quinto della metà calma, come
  l'originale); con 40 non trovava abbastanza titoli con momentum e valore e non sceglieva mai.
  La taratura elenca in `senza_scelte` le strategie che non hanno mai scelto.
- Solo l'S&P 500 (`judged_references`) deve avere i prezzi dal primo mese: VWRL quota dal 2012
  e, senza questa regola, ogni taratura a 16 anni sarebbe risultata "incompleta". A 16 anni la
  riga di VWRL semplicemente manca.

## Due strategie nuove dopo i primi risultati validi (strategie 2.2, 2026-12-25)

A 10 anni (2017-2026) la migliore strategia sui titoli, Qualità + momentum, batteva l'S&P 500
nella prima metà e perdeva nella seconda, con circa l'1,3% l'anno di costi più le imposte
pagate a ogni vendita in guadagno. Regole fissate prima di vedere i risultati:

1. `qualita_momentum_soglia`: Qualità + momentum con una soglia fra comprare (primi 20) e
   tenere (primi 40, `HOLD_RANK`), la tecnica più efficace contro i costi in Novy-Marx e
   Velikov (RFS 2016). Candidata del satellite.
2. `leva_con_tendenza`: `SSO` (S&P 500 a leva 2x giornaliera) quando `SPY` a fine mese è
   sopra la media dei 200 giorni di Borsa, altrimenti `SHY` (Gayed e Bilello 2016; dati
   1928-2015, quindi i 10 anni della Taratura sono fuori campione). Controllo mensile invece
   che giornaliero. **Solo prova**: non è in `CANDIDATES`, perché accettare la leva è una
   scelta di rischio dell'utente. `SSO` è nella watchlist come riferimento (prezzi dai
   download notturni) e la taratura lo carica a parte (`STRATEGY_ONLY_ETFS`), così non
   diventa un candidato del modello ETF né della rotazione; è tassato come ETF.

Scheda nuova `config/strategie/36-leva-con-tendenza.md`; la scheda delle nuove strategie
descrive entrambe. Due prove in più nel contatore dello Sharpe sgonfiato.
