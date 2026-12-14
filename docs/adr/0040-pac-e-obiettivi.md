# ADR 0040 — PAC sullo storico e simulatore di obiettivi

Stato: accettata (terza delle "4 priorita'" della checklist, 12 dicembre 2026)

## Contesto

La checklist chiede la simulazione storica dei piani di accumulo (frequenza, importo,
confronto con l'unica soluzione) e la probabilita' di raggiungere una cifra entro una data
con il proprio PAC. I dati di prezzo della piattaforma partono da fine 2016 per la
watchlist (fino a 16 anni per gli ETF dell'universo storico): troppo pochi anni, e quasi
tutti di rialzo, per trattare la media storica come un'attesa.

## Decisione

- **PAC sullo storico** (`engines/goals/pac.py`): versamento al primo giorno di borsa dal
  giorno scelto (il primo mese dal primo giorno disponibile), livello a rendimento totale
  in euro (cambio BCE del giorno), commissione fissa e percentuale, bollo 0,2% annuo pro
  rata, imposta del 26% sul guadagno finale (ETF: reddito di capitale, ADR 0039).
  Misure: versato, valore, rendimento annuo del denaro (tasso interno), momento peggiore
  rispetto al versato, calo massimo; confronto con l'unica soluzione (stessa somma il
  primo giorno) e con il PAC trimestrale; **finestre mobili** di N anni partite ogni mese
  dello storico (quota sopra il versato, quota migliore dell'unica soluzione, peggiore e
  migliore rendimento).
- **Simulatore di obiettivi** (`engines/goals/montecarlo.py`): 10.000 percorsi da
  **bootstrap a blocchi circolari** di 12 mesi dei rendimenti mensili storici in euro del
  portafoglio scelto (ribilanciato ogni mese), senza ipotesi di normalita'. Costi annui
  (TER, predefinito 0,2%) e bollo tolti ogni mese, inflazione ipotizzata (2%) per i valori
  in euro di oggi, 26% sul guadagno finale. Due varianti sempre affiancate:
  - **storico**: i rendimenti come sono stati;
  - **prudente**: stessi movimenti, media riportata all'ipotesi dell'utente (predefinita
    5% nominale annuo), cosi' la volatilita' e le crisi restano ma la crescita non e'
    quella eccezionale del campione.
  Risultati: probabilita' di raggiungere l'obiettivo, percentili 5-95 finali e per anno,
  quanto manca nella mediana dei casi falliti, **versamento mensile per l'80%** (bisezione
  sugli stessi percorsi).
- Pagina **PAC e obiettivi**, API `POST /api/v1/goals/pac` e `POST /api/v1/goals/simulate`.
  Seme fisso: stesso input, stesso risultato.

## Conseguenze

- Con meno di 24 mesi in comune tra gli strumenti scelti il simulatore rifiuta il calcolo.
- Le probabilita' sono condizionate al campione e alle ipotesi, scritte accanto ai numeri:
  non sono previsioni.
- "PAC con regole" (versare di piu' dopo i cali), "PAC dentro la strategia" e il
  ribilanciamento con i versamenti sono voci successive che riusano `simulate_pac`.
