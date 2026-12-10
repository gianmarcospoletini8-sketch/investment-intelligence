# ADR 0030 — Azione e acquisto a scaglioni

Stato: accettata, Fase 5 (dopo la 5.5)

## Contesto

La scheda decisionale dice quanto vale un titolo e quanto e' buona l'azienda, e il commento
AI chiudeva con un giudizio descrittivo. L'utente vuole una decisione operativa: compra,
verifica, non comprare o vendi, e i prezzi a cui comprare ogni parte della posizione
(es. 30% fra 100 e 90, 20% fra 89 e 80, ...).

## Decisione

- `engines/decision/plan.py` (puro) calcola **azione** e **scaglioni** con regole fisse:
  - `non_valutabile` se la scheda non e' valutabile o manca il prezzo di ingresso;
  - `vendi` (vendi o riduci) solo se il titolo e' nel portafoglio simulato e il prezzo e'
    sopra il Bull, o la qualita' e' bassa e il prezzo e' sopra il Base;
  - `compra` (a scaglioni) se prezzo <= prezzo di ingresso, qualita' non bassa e confidenza
    non bassa;
  - `verifica` se prezzo <= ingresso ma qualita' o confidenza basse, oppure prezzo entro il
    10% sopra l'ingresso;
  - `non_comprare` altrimenti.
- Scaglioni (versione 2, migliorata dalla proposta dell'utente "30% fra 100 e 90, 20% fra
  89 e 80, ..."): quattro scaglioni sotto il prezzo di ingresso I.
  - Passo adattivo: un terzo della volatilita' annua del titolo, fra 5% e 15% (10% se non
    nota). Con passi fissi un titolo volatile attraverserebbe tutti gli scaglioni in una
    settimana normale, uno tranquillo non arriverebbe mai al secondo.
  - Quote per qualita': alta 35/25/20/20 (le aziende migliori raramente scendono molto:
    piu' peso subito), media 25/25/25/25, bassa 15/20/30/35 (piu' peso solo con sconto
    grande). Somma sempre 100% della posizione prevista (ADR 0026), quindi ogni scaglione
    ha l'importo in euro.
  - Lo scaglione che comincia sotto il Bear e' segnalato.
  - Almeno 21 giorni tra due acquisti simulati dello stesso titolo, anche se il prezzo
    attraversa piu' scaglioni insieme: evita di comprare tutto durante un crollo e lascia
    il tempo di rileggere la scheda (e un eventuale nuovo bilancio).
- Dove: in Operativa (valuta di borsa, tuo prezzo di ingresso se l'hai scritto, portafoglio
  simulato per "vendi"); nella scheda decisionale e nella pagina Decisioni (valuta del
  bilancio, ingresso calcolato, senza "vendi").
- Il commento AI riceve `azione_modello` e `scaglione.N` come evidenze e sceglie `azione`
  fra le stesse etichette: puo' confermare o essere piu' prudente, mai piu' aggressivo.
  Se lo e', un controllo dopo il validatore riporta l'azione a quella del modello e lo
  annota (`action_capped`). Versione del prompt 5.5-3, pacchetto 2: i commenti vecchi
  vengono rifatti alla richiesta successiva.

## Conseguenze

- Le soglie (10%, passo, quote, 21 giorni) sono costanti nel motore: cambiarle richiede una nuova versione
  del piano (`PLAN_VERSION`).
- Il piano non viene salvato a parte: si ricalcola dalla scheda salvata, quindi e' sempre
  coerente con il prezzo e il prezzo di ingresso di quella scheda.
- Restano regole meccaniche di uno strumento personale di ricerca, non consulenza
  finanziaria; la pagina lo dice accanto a ogni azione.
