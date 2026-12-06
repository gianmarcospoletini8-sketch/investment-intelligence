# ADR 0004: Python calcola, Claude interpreta

- Stato: accettata (6 dicembre 2026); implementazione in Fase 2

## Decisione
Claude riceve un "pacchetto di evidenze" con risultati gia' calcolati e salvati, ciascuno con
un identificativo. Risponde con un output strutturato in cui ogni numero cita
l'identificativo del dato. Un validatore rifiuta le risposte con numeri non citati o non
corrispondenti. Claude non ha strumenti con effetti esterni.

## Conseguenze
Nessun numero prodotto dal modello entra nei calcoli o nei report senza una fonte nel database.
