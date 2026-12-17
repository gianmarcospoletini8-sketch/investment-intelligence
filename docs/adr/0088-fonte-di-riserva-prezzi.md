# ADR 0088 — Fonte di riserva automatica per i prezzi

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0003 (fonti dei prezzi e riconciliazione), ADR 0086 (quarantena)

## Contesto

Molti strumenti della watchlist (ETF, fondi, titoli aggiunti con la stella) hanno solo
Yahoo come fonte. Se Yahoo smette di rispondere o cambia formato, i loro prezzi si fermano
finche' qualcuno non interviene. La checklist (N7) chiede che arrivino da Tiingo o EODHD
senza interventi.

## Decisione

- Se nessuna delle fonti indicate per uno strumento restituisce prezzi e l'ultimo prezzo
  salvato ha almeno 4 giorni (oltre un fine settimana lungo), il lavoro notturno dei
  prezzi prova una fonte di riserva ricavata dal simbolo Yahoo (`jobs/price_backup.py`):
  - simbolo USA senza suffisso e in dollari: Tiingo, stesso simbolo;
  - suffisso di una borsa europea coperta dal piano gratuito di EODHD: EODHD, con il
    codice di borsa tradotto (`.DE` -> `.XETRA`, `.L` -> `.LSE`, `.AS`, `.PA`, `.SW`,
    `.MC`, `.BR`, `.LS` uguali). Borsa Italiana (`.MI`) e gli indici (`^`) restano senza
    riserva.
- La fonte di riserva non sostituisce quella della watchlist: viene provata ogni notte
  solo finche' i prezzi restano vecchi. Le barre passano dagli stessi controlli e sono
  salvate come prezzi da una sola fonte.
- Al massimo 15 strumenti per notte (limiti dei piani gratuiti: Tiingo 50 richieste
  l'ora, EODHD 20 al giorno). Il risultato del lavoro elenca gli strumenti passati alla
  riserva (`fonte_di_riserva`) e, per ciascuno, l'esito.

## Conseguenze

- Serve la chiave della fonte di riserva nel file `.env` (`IIP_TIINGO_TOKEN`,
  `IIP_EODHD_API_KEY`); senza, nessuna riserva.
- I simboli Tiingo dei fondi comuni USA potrebbero non esistere: in quel caso l'errore
  resta nel risultato del lavoro e il controllo notturno continua a segnalare i prezzi
  vecchi.
