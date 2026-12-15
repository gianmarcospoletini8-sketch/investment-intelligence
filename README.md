# Investment Intelligence Platform

Piattaforma personale di ricerca sugli investimenti: analisi fondamentale, valutazione,
quantitativa, tecnica, macro, portafoglio e rischio. **Python calcola, Claude interpreta.**

> Strumento di ricerca e supporto alle decisioni. Non costituisce consulenza finanziaria
> e non garantisce rendimenti.

Architettura completa: [documento di architettura v0.1](https://claude.ai/artifact/RWWZLmPZ2MArNrNs11p7RV).
Decisioni tecniche: [`docs/adr`](docs/adr). Regole sui dati: [`docs/METHODOLOGY-dati.md`](docs/METHODOLOGY-dati.md).
Fondamentali e valutazione: [`docs/METHODOLOGY-valutazione.md`](docs/METHODOLOGY-valutazione.md).
Analista AI (chiave, costi, limite di spesa): [`docs/ANALISTA-AI.md`](docs/ANALISTA-AI.md).

## Stato: Fasi 0 e 1 completate, Fase 2 in corso

| Componente | Stato |
| --- | --- |
| Schema dati con tracciabilita' obbligatoria (vincoli nel database, tabelle di sola aggiunta) | fatto |
| Core: valute ISO 4217, unita', periodi, natura del dato | fatto |
| Data Access Layer: contratti per dominio, registry con fonti di riserva, quarantena | fatto |
| Vista "as of" contro il look-ahead bias (Python e SQL) | fatto |
| Riconciliazione dei prezzi tra due fonti, punteggio di qualita' | fatto |
| Adapter: SEC EDGAR, FRED/ALFRED, tassi BCE, Tiingo | fatto, testati su dati sintetici |
| Adapter Stooq, yfinance, bilanci ESEF (filings.xbrl.org), ESMA FIRDS, elenchi SEC | fatto, testati su dati sintetici |
| Universo point-in-time (contro il survivorship bias) | fatto: eventi ufficiali + istantanee |
| Verifica delle fonti reali al primo avvio (`iip check-sources`) | fatta il 6/12/2026: tutte OK tranne Stooq, che oggi accetta solo browser |
| Job notturni con recupero dei giorni persi, backup cifrati (ADR 0006) | fatto |
| Bilanci normalizzati US-GAAP/IFRS e indici, comando `iip fondamentali` (ADR 0007) | fatto, Fase 1 |
| WACC, beta, DCF, scenari Bear/Base/Bull, sensitivita', DCF inverso | fatto, Fase 1 (motori) |
| Valutazione automatica con prezzi, curva BCE/Treasury, beta e cambi; comando `iip valuta` (ADR 0008) | fatto, Fase 1 |
| Multipli comparabili (`iip multipli`), DDM nel comando `iip valuta`, somma delle parti (`iip sotp`) (ADR 0009) | fatto, Fase 1 |
| API v1 per l'interfaccia (valutazioni, multipli, prezzi, storico calcoli) (ADR 0010) | fatto, Fase 2 |
| AI Research Analyst con pacchetto di evidenze, validatore dei numeri e limite di spesa (ADR 0010) | fatto, Fase 2 |
| Interfaccia web Next.js con grafici Plotly: prezzi, bilanci, valutazione, multipli, analista AI | fatto, Fase 2 |
| Serie as-of: rendimenti totali da prezzi grezzi + split + dividendi, buchi, qualita', capitalizzazione, trimestri e TTM; comando `iip serie` (ADR 0013) | fatto, Fase 3.1 |
| Analisi tecnica: 16 indicatori con le convenzioni degli autori, assestamento, scheda nell'interfaccia; comando `iip tecnica` (ADR 0014) | fatto, Fase 3.2 |
| Rischio e rendimento con intervalli di confidenza, regressioni Fama-French, punteggi fattoriali; comandi `iip statistiche`, `iip fattori` (ADR 0015) | fatto, Fase 3.3 |
| Backtest con universo storico, esecuzione il giorno dopo, costi e imposte, walk-forward, cassaforte, Sharpe deflazionato e probabilita' di sovradattamento; comando `iip backtest`, pagina "Backtest" (ADR 0016) | fatto, Fase 3.4 |
| Controllo di salute dopo ogni aggiornamento, avvisi su Telegram, `aggiorna.bat` (ADR 0020) | fatto |
| Screener con regole scritte e unita' obbligatorie, esiti passa / non passa / non valutabile, punteggi di qualita' e convenienza separati, confidenza per riga; comando `iip screener`, pagina "Screener" (ADR 0017) | fatto, Fase 3.5 |
| Scheda decisionale per titolo: pilastri qualita'/prezzo/rischio, zona di prezzo, prezzo di ingresso, giudizio e confidenza, storico con scomposizione dei cambi di valore; comando `iip decisione`, pagina "Decisioni", ricalcolo notturno (ADR 0025, [metodologia](docs/METHODOLOGY-decisione.md)) | fatto, Fase 5.1 |
| Watchlist operativa: prezzo di ingresso tuo o calcolato, distanza, quanto comprare (rischio 2% / calo plausibile, tetti 10% titolo e 30% settore), checklist prima di comprare salvata nello storico; comandi `iip operativa`, `iip ingresso`, pagina "Operativa" (ADR 0026) | fatto, Fase 5.2 |
| Avvisi notturni su Telegram (un messaggio, solo se c'e' qualcosa, senza ripetizioni per 7 giorni): zona di ingresso, il tuo prezzo di ingresso, giudizio, valore Base oltre il 10%, correlazioni 60 giorni contro 2 anni (test di Fisher); comando `iip avvisi`, sezione "Avvisi recenti" (ADR 0027) | fatto, Fase 5.3 |
| Diario delle decisioni (anche "non compro") con revisioni a 3/6/12 mesi contro il benchmark, e portafoglio simulato da 10.000 EUR con ordini eseguiti all'apertura successiva e costi reali; avviso se il VaR supera il 2%; pagine Diario e Simulato, comandi `iip diario` e `iip simulato` (ADR 0028) | fatto, Fase 5.4 |
| AI per le decisioni: commento di Claude alla scheda (Sonnet, incrementale, saltato se i dati non cambiano, in blocco il venerdi' notte), avvocato del diavolo con pre-mortem (Opus se lo chiedi), prova alla cieca Haiku/Sonnet/Opus con voti e costi; prompt caching e Batch API, limite 16 $ al mese (ADR 0029) | fatto, Fase 5.5 |
| Azione per titolo (compra a scaglioni, verifica, non comprare, vendi o riduci) e quattro scaglioni sotto il prezzo di ingresso (passo dalla volatilita', quote dalla qualita', 21 giorni tra acquisti), in Operativa e nelle schede; il commento AI puo' solo confermare o essere piu' prudente (ADR 0030) | fatto, Fase 5 |
| Taratura storica: le schede rigiocate a fine mese con i dati di allora, quante volte "compra", distanza tipica dall'ingresso, esito a 12 mesi e scenari con ingresso piu' alto (ADR 0031) | fatto, Fase 5 |
| Stime degli analisti da Yahoo (utile e ricavi attesi, prezzo obiettivo) mostrate come "stima di terzi", mai usate nei calcoli, aggiornate ogni notte (ADR 0041) | fatto |

## Avvio sul computer personale

Guida passo passo: [`docs/PRIMO-AVVIO.md`](docs/PRIMO-AVVIO.md).

## Sviluppo e test

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"      # include yfinance, usato solo come verifica
pytest                        # test unitari
# test sul database: serve un database vuoto dedicato
IIP_TEST_DATABASE_URL=postgresql+psycopg://iip:...@127.0.0.1:5432/iip_test pytest
ruff check src tests && mypy
```

Interfaccia web (cartella `frontend`):

```bash
cd frontend
npm ci
IIP_API_URL=http://127.0.0.1:8000 npm run dev   # http://localhost:3000
npm run lint && npm test && npm run build
```

I test non chiamano mai le fonti reali: usano risposte registrate in `backend/tests/fixtures`,
che sono **sintetiche** (entita' e valori inventati, formato reale).

## Struttura

```
backend/src/iip/
  core/        tipi comuni senza dipendenze (unita', periodi, tracciabilita')
  dal/         Data Access Layer: contratti, adapter, validazione, riconciliazione, as-of
  db/          tabelle e repository (scrittura solo in aggiunta, lettura as-of)
  analysis/    composizione: valutazioni e report dal database
  ai/          AI Research Analyst: evidenze, chiamata a Claude, validatore
  api/         FastAPI /api/v1
frontend/             interfaccia Next.js (React, TypeScript, Plotly)
backend/migrations/   migrazioni Alembic (lo schema e i vincoli vivono qui)
docs/adr/             decisioni tecniche
```

Le dipendenze vanno solo verso il basso (`api` -> `db` -> `dal` -> `core`): un test lo verifica.
