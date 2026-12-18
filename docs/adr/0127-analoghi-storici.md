# ADR 0127 — Analoghi storici

Data: 2026-12-18 · Stato: accettata

## Contesto
Idea dell'utente nella lista dei desideri: trovare nel passato i casi simili a oggi (NVIDIA
oggi contro Cisco nel 2000) e dire se la somiglianza conta davvero, con un test.

## Decisione
- Motore puro `engines/analogs.py` (modello 1.0). Fine mese a rendimento totale; la finestra
  di oggi (24 mesi di default) e' confrontata con ogni finestra della stessa lunghezza di ogni
  titolo dell'elenco (o anche dell'universo storico, con i titoli usciti dall'indice) tramite
  correlazione dei logaritmi dei prezzi: conta la forma, non il livello.
- Nessuno sguardo al futuro: una finestra vale solo se i mesi successivi (12 di default) sono
  gia' noti; per il titolo stesso le finestre finiscono almeno quell'orizzonte prima di oggi.
- Al massimo 10 analoghi con correlazione >= 0,7, al massimo 2 per titolo e senza
  sovrapposizioni.
- Confronto con la base (rendimenti in avanti di tutte le finestre): Mann-Whitney e
  probabilita' che lo stesso numero di finestre prese a caso (2000 estrazioni, seme fisso) si
  allontani dalla media almeno quanto gli analoghi. Il verdetto in pagina usa quest'ultima.
- `GET /api/v1/instruments/{id}/analogs?mesi=&dopo=&correlazione=&esteso=`; sezione nella
  pagina del titolo, calcolata solo su richiesta (carica i prezzi di tutti i titoli).

## Conseguenze
- Le finestre dello stesso periodo sono correlate tra loro (mercato comune): i valori p sono
  ottimisti e lo diciamo. Nessuna variabile di valutazione (P/E) per ora: solo il prezzo.
- Senza universo storico il campione soffre di sopravvivenza (solo titoli di oggi).
