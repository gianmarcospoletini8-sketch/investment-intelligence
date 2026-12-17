# ADR 0054 — Errori ricorrenti dal diario

Stato: accettata (checklist N3 "Errori ricorrenti dal diario", 17 dicembre 2026)

## Contesto

Le revisioni a 3, 6 e 12 mesi (ADR 0028) giudicano una decisione alla volta, ma gli errori
che costano di piu' a un investitore privato sono abitudini: comprare dopo che un titolo e'
gia' salito molto, vendere presto i titoli in guadagno, tenere a lungo quelli in perdita,
operare troppo spesso. Si vedono solo guardando tutte le decisioni insieme.

## Decisione

- Motore puro `engines/paper/behaviour.py` (modello 1.0), composizione in
  `analysis/paper.py` con i rendimenti in euro a rendimento totale e il benchmark del
  simulato (60% SPY + 40% EXSA). Quattro abitudini:
  - **rincorsa**: acquisto dopo 3 mesi con il titolo almeno 10 punti sopra il benchmark;
    si dice anche come sono andati quei titoli nei 6 mesi dopo;
  - **vendere presto i vincitori**: vendita in guadagno (dall'ultimo "compro") seguita da
    almeno 5 punti sopra il benchmark nei 6 mesi dopo; contano solo le vendite con 6 mesi
    gia' trascorsi;
  - **tenere i perdenti**: titoli comprati e mai venduti, in perdita di almeno il 20% da
    oltre 6 mesi;
  - **operare troppo**: almeno 12 decisioni compro o vendo negli ultimi 90 giorni, oppure
    almeno 3 giri compro-vendo con durata mediana sotto i 3 mesi.
- Un'abitudine si segnala solo se si ripete: almeno 2 casi e, per rincorsa e vendite, almeno
  il 40% delle decisioni dello stesso tipo. Ogni abitudine trovata porta i numeri delle
  decisioni e un suggerimento pratico.
- API `GET /api/v1/journal/patterns`; riquadro "Errori ricorrenti" nella pagina Diario.
  Nessuna AI, nessuna migrazione.

## Conseguenze

- Con poche decisioni le abitudini restano "non trovate": e' voluto, un caso isolato puo'
  essere sfortuna.
- Le soglie sono scelte ragionevoli, non stimate: si potranno rivedere quando il diario
  avra' abbastanza decisioni.
- Non financial advice.
