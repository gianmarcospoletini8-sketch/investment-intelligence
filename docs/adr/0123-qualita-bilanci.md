# ADR 0123 — Qualità dei bilanci: Piotroski, Sloan, Beneish

Stato: accettata (2026-12-17)

## Contesto
La checklist (area D) chiede segnali di contabilita' aggressiva: utili che crescono senza
cassa, Piotroski e Beneish score.

## Decisione
- Motore puro `engines/fundamentals/earnings_quality.py`, anno per anno su esercizi
  consecutivi (ultimi 10):
  - Piotroski F-score (9 segnali); ROA con l'attivo di fine anno per tutti gli anni; "nuove
    azioni" con tolleranza dello 0,5%; meno di 7 segnali calcolabili = punteggio parziale.
  - Accantonamenti di Sloan: (utile netto - cassa operativa) / attivo medio; soglia 10%.
  - Beneish M-score a 8 variabili, soglia -1,78 (Beneish 1999).
- Crediti commerciali, spese generali e immobilizzazioni materiali servono solo al Beneish:
  `analysis/earnings_quality.py` li legge dai fatti XBRL dello stesso esercizio (valori di
  fine periodo o durata annuale, stessa valuta del bilancio), senza toccare l'elenco delle
  voci canoniche usato da valutazioni e schede (nessun cambiamento alle loro impronte).
- Una voce mancante lascia l'indicatore vuoto con l'elenco di cosa manca.
- API `GET /api/v1/instruments/{id}/earnings-quality`; riquadro "Qualità dei bilanci" nella
  pagina del titolo.

## Conseguenze
- Banche e assicurazioni: indicatori poco significativi (detto nella nota).
- Per i bilanci europei ESEF molte voci IFRS hanno nomi diversi: il Beneish restera' spesso
  non calcolabile.
