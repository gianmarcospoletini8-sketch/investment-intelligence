# ADR 0003: Data Access Layer con contratti per dominio

- Stato: accettata (6 dicembre 2026)

## Contesto
Si parte solo con fonti gratuite, fragili e con licenze limitate; in futuro potranno
aggiungersi fornitori a pagamento.

## Decisione
- I moduli di analisi dipendono solo dai contratti (`FundamentalsProvider`, `PriceProvider`,
  `MacroProvider`, `FxProvider`), mai da un adapter concreto. Solo il DAL usa la rete.
- Ogni adapter dichiara livello (`official`, `third_party`, `unofficial`), licenza
  (`personal`, `internal`, `redistributable`) e limiti di chiamate.
- L'ordine delle fonti per dominio sta nella configurazione; il registry passa alla fonte
  di riserva quando una fonte fallisce.
- Prezzi salvati non rettificati, con dividendi e split come eventi separati: le rettifiche
  le calcola la piattaforma.
- I dati che falliscono i controlli vanno in quarantena, non vengono scartati in silenzio.
- I prezzi vengono riconciliati tra due fonti; il disaccordo va in quarantena.

## Conseguenze
Aggiungere un fornitore significa scrivere un adapter. Prima di un uso commerciale, il campo
licenza permette di elencare i dati da sostituire.
