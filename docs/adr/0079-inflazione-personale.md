# ADR 0079 — Inflazione personale

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0064 (fondo di emergenza), ADR 0040 (PAC e obiettivi)

## Contesto

La checklist (N5) chiede di confrontare il proprio paniere di spesa con l'inflazione
ufficiale, per misurare il rendimento reale che conta davvero.

## Decisione

- Nuova fonte ufficiale `ecb_hicp`: indici armonizzati dei prezzi al consumo dell'Italia
  (HICP, ISTAT/Eurostat) dal Data Portal della BCE, dataset HICP (ECOICOP 2, 13 capitoli,
  base 2025=100) che dal 4 febbraio 2026 sostituisce il vecchio ICP. Una sola richiesta per
  indice generale e capitoli; job notturno `prices_hicp` (la prima volta 6 anni). Il
  `known_at` e' stimato al 20 del mese dopo (o al download, se prima).
- Motore `engines/goals/inflation.py` (modello 1.0): inflazione personale a 12 mesi =
  media delle variazioni dei capitoli pesate con la quota di spesa; indice personale
  composto mese per mese sugli ultimi 5 anni, accanto a quello ufficiale.
- API `POST /goals/inflation` con i pesi; i pesi non vengono salvati sul server ma solo nel
  browser (come il fondo di emergenza). Scheda "La tua inflazione" nella pagina Obiettivi.

## Conseguenze

- Pesi fissi: approssimazione accettabile sui 12 mesi, meno su 5 anni se la spesa cambia.
- Codici dei capitoli e nome delle colonne del nuovo dataset non verificati dal contenitore
  di sviluppo (BCE non raggiungibile): da controllare sul PC con il primo aggiornamento.
