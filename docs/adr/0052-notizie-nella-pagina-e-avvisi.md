# ADR 0052 — Notizie nella pagina del titolo, movimenti anomali e risultati in arrivo

Stato: accettata, notizie passo N.4

## Contesto

Ultimo passo del piano notizie approvato il 12 dicembre 2026 (ADR 0035): rendere usabili
ogni giorno le notizie, il loro peso misurato (ADR 0036) e il tono letto dall'AI (ADR 0038).
Lo studio degli eventi ha mostrato che solo i risultati trimestrali muovono il prezzo in
modo forte (circa 4 volte un giorno normale): la data dei prossimi risultati e' quindi
l'informazione piu' utile prima di comprare. Numerazione: le ADR 0039-0051 sono riservate
al thread della checklist.

## Decisione

- **Date dei prossimi risultati.** Calendario Finnhub (`/calendar/earnings`, piano
  gratuito): una sola richiesta a notte per tutti i titoli USA, 45 giorni avanti, nel job
  `news`. Tabella `earnings_date` (migrazione 0014, solo aggiunta): una riga per data e
  giorno di scarico; vale l'ultimo scarico (se un titolo sparisce dall'ultimo scarico le
  sue date vecchie non valgono piu': potrebbero essere state spostate). Senza data
  annunciata (titoli europei, o nessuna chiave) si **stima** dai comunicati 8-K sui
  risultati: ultima data piu' l'intervallo mediano degli ultimi quattro, solo se gli
  intervalli sono trimestrali (70-110 giorni) e la stima non e' gia' scaduta. La pagina
  dice sempre se la data e' annunciata o stimata.
- **Movimento anomalo** di una seduta: modello di mercato dello studio degli eventi (250
  sedute, 10 di distanza); evidenziato nella pagina se supera 2,5 volte la deviazione tipica
  dei residui, avviso se supera 3 volte e almeno il 2% in valore assoluto.
- **Avvisi Telegram** (regole avvisi 1.1), nello stesso messaggio notturno degli altri:
  - "Movimenti anomali e notizie": ultima seduta anomala, con la notizia principale della
    seduta (prima i comunicati, poi le notizie piu' rilevanti per l'AI, con il tono) o
    "nessuna notizia trovata nelle fonti: da controllare";
  - "Risultati in arrivo": entro 7 giorni, con ora (prima dell'apertura / dopo la
    chiusura) e quanto si muove di solito il titolo quel giorno (studio degli eventi a 10
    anni), con l'invito a non comprare tutto alla vigilia.
  Un errore in questi avvisi non ferma gli altri (punto di salvataggio nella transazione).
- **Pagina del titolo**, sezione "Notizie": prossimi risultati, riquadri (storie, lette
  dall'AI, tono degli ultimi 7 giorni, movimenti forti), grafico del prezzo con comunicati,
  notizie rilevanti colorate per tono e movimenti senza notizie, tabella delle sedute forti
  con le notizie, "Quanto pesano sul prezzo" (studio degli eventi a 10 anni, su richiesta
  perche' richiede qualche secondo), elenco delle notizie con filtro sulla rilevanza.
- **Pagina "Notizie"** della watchlist: risultati nelle prossime due settimane, poi titolo
  per titolo ultimo movimento, tono e notizie rilevanti.
- API: `GET /api/v1/instruments/{id}/news-moves`, `GET /api/v1/news/feed`.

## Conseguenze

- Le date annunciate servono la chiave Finnhub e coprono solo i titoli USA; per gli
  europei c'e' solo la stima, e solo se depositano 8-K/6-K con i risultati.
- I movimenti anomali usano due anni di prezzi: per un titolo appena aggiunto non ci sono.
