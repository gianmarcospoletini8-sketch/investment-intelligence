# ADR 0036 — Peso dei comunicati sul prezzo (studio degli eventi)

Stato: accettata, notizie passo N.2

## Contesto

Passo N.2 del piano notizie approvato il 12 dicembre 2026 (ADR 0035): misurare quanto le
notizie muovono il prezzo, in Python, senza AI e senza look-ahead.

## Decisione

- **Eventi studiati: i comunicati ufficiali** (8-K con i loro item, 6-K). Hanno storico
  lungo, orario preciso e una classificazione che non dipende dall'AI. Le notizie delle
  testate sono quasi quotidiane per i titoli seguiti: finche' l'AI non dice quali contano
  (N.3) renderebbero "giorno di notizie" quasi ogni seduta, quindi qui sono solo contate.
- Un evento per seduta di reazione e argomento (argomento principale del comunicato
  secondo l'ordine di `topics.PRIORITY`); nel gruppo "tutti" un evento per seduta.
- **Modello di mercato** (MacKinlay 1997) stimato per ogni evento su 250 sedute che
  finiscono 10 sedute prima, togliendo le sedute di altri eventi; almeno 120 sedute.
  Indice: `benchmark` della watchlist (SPY per i titoli USA, EXSA per gli europei).
  Rendimenti totali as-of dalla serie standard (ADR 0013).
- **Misure**: movimento anomalo del giorno 0 e CAR su [0,+1], [+2,+5], [+6,+20];
  - **peso** = |z| medio del giorno dell'evento diviso |z| medio delle sedute senza
    eventi, con test di Mann-Whitney unilaterale. Si usa il valore assoluto perche',
    senza il tono, i movimenti in su e in giu' si compensano;
  - direzione media dei CAR[0,+1] standardizzati (test t, Boehmer-Musumeci-Poulsen);
  - **continuazione o ritorno** = media di segno(CAR[0,+1]) x CAR[+2,+20], test t;
  - volume del giorno 0 rispetto alla mediana delle sedute da -60 a -11 (non calcolato
    se nel mezzo c'e' uno split);
  - quota della varianza anomala nelle sedute con comunicati rispetto alla loro quota di
    sedute.
- Test con almeno 5 eventi, soglia 5%. Le frasi di lettura sono costruite dai numeri.
- **Dove**: `engines/news/impact.py` (puro), `analysis/news_impact.py`; API
  `GET /api/v1/instruments/{id}/news-impact?years=10` e `GET /api/v1/news/impact`
  (tutti i titoli insieme); comando `iip impatto-notizie [TITOLO] [--anni N]`, che per
  tutti i titoli registra il calcolo in `calc_run` (`impatto_notizie` 1.0).

## Conseguenze

- Si sa, per ogni titolo e tipo di comunicato, se gli eventi muovono il prezzo piu' di un
  giorno normale e se dopo il movimento c'e' deriva o ritorno. Non si sa ancora in che
  direzione andra' il prossimo: per quello serve il tono (N.3, solo sulle notizie nuove).
- Limite: 8-K diversi nello stesso giorno, o notizie di testata nello stesso giorno del
  comunicato, non sono separabili: il movimento e' attribuito al comunicato principale.
- Gli europei hanno comunicati SEC solo se depositano alla SEC (SAP, ASML, ENI, TTE).
