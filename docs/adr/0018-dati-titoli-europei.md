# ADR 0018: dati dei titoli europei con seconda fonte, conferma a posteriori e 20-F SEC

- Stato: accettata (7 dicembre 2026)

## Contesto
Con le sole fonti gratuite i titoli europei avevano dati piu' deboli di quelli USA:
- prezzi da una fonte sola (Yahoo, non ufficiale, gia' rettificata per split): qualita'
  della serie circa 0,39, sotto la soglia di molti screen; Stooq e' inutilizzabile
  (controllo anti-robot);
- l'unica fonte gratuita che dichiara le borse europee, EODHD, da' solo l'ultimo anno
  di storico (20 richieste al giorno, uso personale);
- un prezzo gia' salvato come "fonte singola" non poteva piu' essere confermato: la
  tabella e' di sola aggiunta e la nuova versione con la stessa `known_at` veniva ignorata;
- bilanci ESEF incompleti: SAP non e' su filings.xbrl.org; ENI e TotalEnergies non
  dichiarano le azioni in circolazione; TotalEnergies non presenta utile operativo ne'
  utile ante imposte e usa voci proprie (estensioni `tot:`) per capex e ammortamenti.

## Decisione
**Prezzi**
- EODHD e' la seconda fonte dei titoli europei (`IIP_EODHD_API_KEY`; simboli
  `SAP.XETRA`, `ASML.AS`, `TTE.PA`, `EXSA.XETRA`). Si usa il `close` come
  scambiato (prezzo grezzo); il confronto con Yahoo (rettificato per split) passa per gli
  split noti (`reconcile.split_multipliers`).
- Ogni fonte recupera il proprio storico (`fetch_start` per fonte): una fonte aggiunta
  dopo scarica tutto quello che offre (EODHD gratuito: 365 giorni), poi un giorno alla
  volta. Lo storico confermato cresce cosi' ogni giorno.
- **Conferma a posteriori**: per i giorni gia' salvati come fonte singola, se la seconda
  fonte concorda (tolleranza 0,5%) si aggiunge una nuova versione della stessa barra con
  esito `agreed`; se la smentisce una versione `disputed` (migrazione 0005), che toglie il
  giorno dalle serie, e il caso va in quarantena. La nuova versione ha `known_at` = ora
  della conferma: le analisi "alla data" di prima continuano a vedere il prezzo come fonte
  singola (nessun look-ahead).
- La qualita' della serie (ADR 0013) conta la conferma sull'ultimo anno, il periodo che
  alimenta prezzo, momentum e volatilita'. Gli anni precedenti restano a fonte singola e la
  serie lo dice in una nota con i giorni confermati.

**Bilanci**
- `sec_cik` nella watchlist: TotalEnergies (CIK 879764), ENI (1002242) e ASML (937966)
  depositano il bilancio annuale alla SEC (20-F). Il job `fundamentals_us` ne scarica i
  dati e li salva sotto il LEI della societa' (stessa entita' legale), solo `ifrs-full:` e
  `dei:` per non mescolare principi contabili. La fonte resta `sec_edgar` e il
  riferimento al deposito resta quello del 20-F.
- Effetti: le azioni in circolazione arrivano dalla copertina del 20-F
  (`dei:EntityCommonStockSharesOutstanding`, ufficiale) invece della media ponderata
  stimata; dove ESEF e 20-F riportano lo stesso dato, un valore diverso genera un avviso
  nel bilancio (controllo incrociato tra due fonti ufficiali).
- SAP: subject = CIK 1000184 (20-F), perche' non ha depositi su filings.xbrl.org.
- Utile ante imposte non riportato: utile consolidato (incluse le minoranze) + imposte,
  identita' contabile IAS 1, natura `derived`. Se manca l'utile della capogruppo si usa
  l'utile consolidato, con nota.
- **Estensioni ESEF** (`concepts.EXTENSIONS`): si mappa una voce propria solo se la
  societa' non riporta il concetto standard (ultimo candidato), se nome e posizione
  indicano la stessa grandezza (al massimo piu' ampia, e lo si scrive) e con una nota
  "voce propria della societa'" sulla voce. Prime voci: capex e ammortamenti di
  TotalEnergies.

## Limiti che restano (dichiarati)
- Prima dell'ultimo anno i prezzi europei restano a una fonte sola: nessuna fonte
  gratuita da' lo storico lungo delle borse europee con un'API; le borse lo vendono.
- EODHD gratuito e' solo per uso personale e permette 20 richieste al giorno: bastano
  per 5 titoli europei, non per un universo ampio.
- Le estensioni non elencate restano non mappate: si aggiungono una alla volta, dopo
  averle viste sui depositi reali.
- Il backtest legge solo le versioni `agreed` e `single_source`: un giorno smentito a
  posteriori resta visibile li' con la versione di allora (raro; da rivedere se capita).

- ENI: EODHD non copre Borsa Italiana (`ENI.MI` risponde 404; la ricerca del 8/12/2026
  elenca ENI solo su borse tedesche, con pochi scambi e chiusure in orari diversi, non
  confrontabili con Milano alla tolleranza dello 0,5%). I prezzi di ENI restano da Yahoo
  soltanto.

## Alternative scartate
- Promuovere tutto lo storico di Yahoo a "confermato" se l'ultimo anno concorda: sarebbe
  una conferma inventata per gli anni precedenti.
- Riscrivere l'esito delle barre gia' salvate: violerebbe la sola aggiunta e il look-ahead.
- Leggere i siti delle borse (Euronext, Borsa Italiana, Xetra): niente API, condizioni
  d'uso restrittive, formati instabili.
