# ADR 0046 — Dividendo netto reale

Stato: accettata (checklist N2 "Dividendo netto reale", 12 dicembre 2026)

## Contesto

Il rendimento da dividendi mostrato finora e' lordo. Per un residente in Italia un
dividendo estero subisce prima la ritenuta del Paese della societa', poi il 26% italiano
sul resto, senza credito d'imposta: 100 dollari di dividendo USA diventano 62,90 con il
modulo W-8BEN e 51,80 senza.

## Decisione

- `engines/tax/dividends.py` (regole DIV-2026.1): tabella delle ritenute per Paese
  (ritenuta di base, minima ottenibile, come ottenerla) per USA, Germania, Svizzera,
  Francia, Spagna, Paesi Bassi, Regno Unito, Italia; fonti fiscoinvestimenti.it
  ("Dividendi esteri 2026") e GlobeTax (database 2026), verificate il 2026-12-14. Paese della
  societa' dal prefisso ISIN; senza ISIN, CIK della SEC e prezzi in dollari = USA. Paese
  non in tabella: solo il 26%, detto nella nota.
- Netto = lordo - ritenuta estera - 26% x (lordo - ritenuta estera). Si mostrano anche
  l'eccedenza rimborsabile e il netto se la si recupera.
- ETF a distribuzione: le ritenute sui dividendi delle societa' sono gia' dentro il fondo;
  resta il 26%.
- `IIP_TAX_W8BEN` (predefinito true): modulo W-8BEN consegnato alla banca.
- Rendimento lordo e netto dei dividendi pagati negli ultimi 12 mesi, sezione nella pagina
  Fiscale, API `GET /api/v1/dividends/net`.

## Conseguenze

- Le simulazioni (taratura, simulato, PAC) restano con i dividendi reinvestiti lordi: il
  netto e' un confronto a parte. Portarlo dentro le curve richiede la storia dei dividendi
  separata dal prezzo per ogni strumento, prossimo passo possibile.
- Le aliquote cambiano raramente ma cambiano: la versione delle regole e' nella risposta.
