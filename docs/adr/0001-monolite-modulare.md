# ADR 0001: monolite modulare

- Stato: accettata (6 dicembre 2026)

## Contesto
Un solo sviluppatore, uso personale, esecuzione sul computer personale. 12 moduli previsti.

## Decisione
Un unico backend Python con moduli a confini netti, un database PostgreSQL, un frontend
Next.js, tutto in un solo repository. Le dipendenze vanno solo verso il basso
(`api` -> `db` -> `dal` -> `core`, poi motori -> composizione -> interpretazione) e un test
sugli import lo verifica.

## Conseguenze
Un solo deploy e test semplici. Un modulo pesante (es. backtest) potra' diventare un servizio
separato senza riscritture, perche' i moduli comunicano solo tramite interfacce tipizzate.
