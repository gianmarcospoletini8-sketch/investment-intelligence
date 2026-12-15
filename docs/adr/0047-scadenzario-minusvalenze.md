# ADR 0047 — Scadenzario delle minusvalenze

Stato: accettata (checklist N2 "Scadenzario delle minusvalenze", 12 dicembre 2026)

## Contesto

Una minusvalenza si puo' usare fino al 31 dicembre del quarto anno dopo il realizzo
(ADR 0039); poi si perde. La pagina Fiscale mostrava gia' le scadenze, ma senza un
avviso e senza dire quali guadagni realizzare per usarla.

## Decisione

- `harvest_ideas` (`engines/tax/italy.py`): dato l'importo che scade entro un anno, quali
  guadagni latenti realizzare, solo tra i redditi diversi (azioni, ETC/ETN, obbligazioni,
  titoli di Stato pesati al 48,08%); i guadagni degli ETF sono redditi di capitale e non
  compensano. Prima le posizioni con il guadagno maggiore (meno operazioni); per ognuna
  quota da vendere, zainetto usato e imposta risparmiata.
- Pagina Fiscale: riquadro con le idee per il portafoglio simulato.
- Avviso Telegram (nuovo tipo `minusvalenza`, titolo "Zainetto fiscale") quando una
  minusvalenza dello zainetto (impostazioni `IIP_TAX_CARRY_EUR` e simulato) scade entro 90
  giorni, con le idee. Una volta per anno e importo residuo.

## Conseguenze

- In Italia non c'e' una regola che vieti di ricomprare subito lo stesso titolo; costano
  pero' commissioni e spread di due operazioni, detto nella pagina.
- Le idee riguardano il portafoglio simulato: per il conto reale servono le posizioni vere
  (importazione del portafoglio, fuori da questa voce).
