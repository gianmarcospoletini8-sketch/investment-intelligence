# ADR 0021: misure di rischio del portafoglio e verifica del VaR

- Stato: accettata (8 dicembre 2026), Fase 4.2
- Valori approvati con il progetto della Fase 4 (7 dicembre 2026): VaR 97,5% a 1 giorno
  piu' Expected Shortfall, finestra 2 anni (504 sedute), EWMA lambda 0,94.

## Contesto
Un solo numero di rischio inganna: il VaR normale sottostima le code, quello storico
dipende dalla finestra, nessuno dei due vede che il mercato si e' agitato di recente. E un
VaR mai confrontato con le perdite reali non si sa se funziona.

## Decisione
- Nuovo pacchetto puro `iip.engines.risk` (`measures`): VaR/ES storici, normali, EWMA,
  contributi di Euler, test di Kupiec e Christoffersen, VaR storico mobile.
- `engines.portfolio.risk` costruisce i rendimenti giornalieri **in euro** dei titoli
  (rendimenti totali as-of per il cambio BCE del giorno, ultimo entro 7 giorni) sul
  calendario comune; un titolo senza seduta in un giorno (festivita' locale) ha
  rendimento zero quel giorno e recupera il successivo (dichiarato).
- **Portafoglio di oggi**: pesi di fine periodo per i rendimenti degli ultimi
  `finestra_sedute` giorni (simulazione storica); la liquidita' ha rendimento zero.
  Tre stime affiancate: storica (quantile empirico, ES = media delle perdite oltre il
  VaR), normale (media e covarianza campionarie), EWMA (RiskMetrics, media zero).
  Con meno di 250 sedute comuni le misure non si calcolano, con il motivo.
- **Contributi al rischio** (Euler): `w_i (Sigma w)_i / sigma_p`, in quota della
  volatilita' del portafoglio; sommano a 1 e possono essere negativi.
- **Verifica del VaR** sui rendimenti realizzati del portafoglio (pesi dell'epoca): VaR
  storico stimato ogni giorno sui `finestra_verifica` (250) giorni precedenti, solo
  dati passati. Kupiec (numero di superamenti), Christoffersen (indipendenza e copertura
  condizionata), soglia 5%, con un esito in parole. Servono almeno 310 rendimenti.
- Parametri nel file del portafoglio, blocco `rischio` (`livello`, `finestra_sedute`,
  `lambda_ewma`, `finestra_verifica`), registrati in `calc_run` con il risultato.
- Nessuna nuova tabella: le misure fanno parte del risultato del portafoglio (modello
  `portafoglio`, ADR 0019).

## Conseguenze
- I titoli europei con una sola fonte (qualita' 0,39) entrano nelle misure come gli
  altri: la confidenza del portafoglio resta quella dell'ADR 0019, e lo dice.
- Il VaR storico con 250 giorni tende a pochi superamenti in piu' del previsto anche
  quando i dati sono "buoni" (errore di stima del quantile): l'esito va letto insieme
  al p-value, non come verita' assoluta.
- Stress test ed esposizioni ai fattori (4.3, ADR 0022) usano la stessa matrice dei
  rendimenti in euro.
