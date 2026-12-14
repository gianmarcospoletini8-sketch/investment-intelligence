# ADR 0041 — Regimi di mercato

Stato: accettata (quarta delle "4 priorita'" della checklist, 12 dicembre 2026)

## Contesto

La checklist chiede di riconoscere la fase di mercato (espansione, recessione, tensione,
valutazioni care) e di vedere come si sono comportati titoli ed ETF in fasi simili. Il
rischio principale e' il look-ahead: i dati macro vengono rivisti, e una fase decisa con i
dati di oggi sembra prevedibile a posteriori. Servono solo fonti gratuite.

## Decisione

- **Tre lenti**, calcolate a fine di ogni mese dal 1990 con i soli valori noti in quel
  momento (versioni storiche dal database, `known_at`; percentili sulla storia fino a quel
  mese, i valori uguali contano a meta'):
  - **ciclo economico** dal CFNAI media a 3 mesi della Fed di Chicago (FRED `CFNAIMA3`,
    con versioni ALFRED): sopra/sotto 0 e variazione a 3 mesi -> espansione,
    rallentamento, contrazione, ripresa; sotto -0,7 *segnale di recessione* (soglia della
    Fed di Chicago);
  - **tensione** da VIX (FRED `VIXCLS`) e spread Baa - Treasury 10 anni (FRED `BAA10Y`),
    media del mese: calma sotto il 30esimo percentile, tesa dall'80esimo, panico dal
    95esimo o VIX medio da 35;
  - **valutazione** dal CAPE di Shiller (nuova fonte `shiller`, file `ie_data.xls`,
    mensile dal 1881): cara dall'80esimo percentile, economica fino al 20esimo.
    `known_at` = fine mese + 35 giorni, stimato (il file non ha date di pubblicazione).
- Si scaricano anche `BAMLH0A0HYM2` (spread high yield; su FRED solo gli ultimi anni, per controllo) e
  `T10Y3M` (curva) per i prossimi passi.
- **Rendimento per fase**: per ogni strumento non azionario della watchlist e per ogni
  settore (media a pesi uguali dei titoli), il rendimento totale del **mese successivo**
  alla classificazione, raggruppato per fase: media, quota di mesi positivi, numero di
  mesi, t. Valuta dello strumento. Sotto 24 mesi la pagina scrive "pochi".
- Pagina **Regimi**: fase attuale con i numeri, tabella per lente, CAPE nel tempo, ultimi
  24 mesi. API `GET /api/v1/regimes`. Motore puro in `engines/regime/classify.py`.

## Conseguenze

- Descrittivo, non un segnale operativo: nessuna regola di acquisto usa ancora le fasi.
  Usarle nella taratura richiede prima il controllo fuori campione (punto successivo della
  checklist).
- L'indirizzo del file di Shiller e' configurabile (`IIP_SHILLER_URL`): se cambia, il job
  `cape_shiller` segnala l'errore nel controllo di salute e la lente di valutazione resta
  vuota senza fermare il resto.
- Prezzi della watchlist da fine 2016: per ora pochi mesi per fase; l'universo storico
  (ETF fino a 16 anni) allarga il campione in seguito.
