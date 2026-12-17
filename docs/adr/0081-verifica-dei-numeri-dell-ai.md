# ADR 0081 — Verifica dei numeri dell'AI

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0004 e 0010 (validatore), ADR 0059 (controllo di qualita'), ADR 0072 (rischi del 10-K)

## Contesto

La checklist (N6) chiede un controllo automatico che confronti ogni numero scritto da Claude
con i dati calcolati da Python e segnali quelli che non tornano. Il validatore esiste dalla
Fase 2 per commenti e report, ma: non controllava il segno, non copriva i riassunti dei
rischi del 10-K e il suo lavoro non era visibile.

## Decisione

- Nuova regola del validatore `segno_non_corrispondente`: un numero scritto con il segno
  ("-5,0%", "+5,0%") e' sbagliato se tutte le evidenze citate che lo riportano con un segno
  hanno quello opposto. Prudente: un numero senza segno nelle evidenze non blocca nulla, il
  segno espresso a parole resta non verificato (limite documentato).
- Rischi del 10-K: ogni numero di un rischio deve comparire nei paragrafi che cita, ogni
  numero della sintesi in almeno un paragrafo; i rischi che non tornano vengono tolti (testo
  "partial", non rigenerato ogni notte).
- Motore `engines/ai_numbers.py`: per lavoro (commento, avvocato, prova, report, rischi)
  frasi controllate e con errori al primo tentativo, conteggio per regola, ultimi 20 casi.
  API `GET /ai/number-check` (90 giorni), sezione nella pagina Consumo AI.
- Nessuna rigenerazione dei commenti esistenti: la regola vale per i testi nuovi.

## Conseguenze

- Qualche frase in piu' puo' essere tolta; il controllo di qualita' (ADR 0059) lo misura.
