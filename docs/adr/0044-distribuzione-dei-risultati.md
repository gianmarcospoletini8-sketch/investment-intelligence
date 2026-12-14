# ADR 0044 — Distribuzione dei risultati possibili nella taratura

Stato: accettata (checklist N1 "Distribuzione dei risultati possibili", 12 dicembre 2026)

## Contesto

La taratura mostra un solo percorso storico per combinazione. Lo stesso vantaggio medio
puo' arrivare con anni buoni e cattivi in ordine diverso, e chi segue una strategia la
abbandona di solito dopo qualche anno di fila sotto l'indice. Serve vedere la gamma di
esiti plausibili e quanto spesso capita di restare tre anni sotto l'S&P 500.

## Decisione

- `outcome_distribution` (`engines/decision/trials.py`): 2.000 percorsi con bootstrap a
  blocchi circolari di 12 mesi dei rendimenti mensili della combinazione, con **gli stessi
  mesi per la combinazione e per l'S&P 500** (resta la correlazione tra i due), lunghezza
  uguale al periodo vero, seme fisso (risultati ripetibili).
- Per ogni combinazione: rendimento annuo e vantaggio annuo sull'indice ai percentili 5,
  50, 95; probabilita' di finire sotto l'indice e di perdere; probabilita' di attraversare
  almeno 36 mesi di fila sotto l'indice; nella storia vera, la quota di finestre di 36 mesi
  sotto l'indice. Le curve sono gia' al netto delle imposte (ADR 0042).
- Combinazioni: tutte le strategie a pesi, le cinque migliori altre prove per rendimento,
  l'FTSE All-World e i pesi uguali (al massimo 15, per tenere breve la taratura).
- Pagina Taratura: tabella "Distribuzione dei risultati possibili".

## Conseguenze

- Il rimescolamento a blocchi conserva le fasi lunghe un anno ma non i cicli piu' lunghi:
  le probabilita' sono indicative, non previsioni. Non cambia nessuna regola di acquisto.
