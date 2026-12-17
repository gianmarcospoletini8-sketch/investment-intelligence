# ADR 0074 — Compensi contro risultati

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0069 (segmenti, stessa lettura XBRL della SEC), ADR 0070 (allocazione del capitale)

## Contesto

La checklist (N4) chiede se il capo azienda viene pagato in base ai risultati per
l'azionista. Dal 2023 la SEC chiede nelle deleghe di voto (DEF 14A, Item 402(v)) la tabella
"Pay versus Performance", etichettata in XBRL con la tassonomia `ecd`: compenso dichiarato
(SCT) e "effettivamente pagato" (CAP) del capo azienda e, in media, degli altri dirigenti,
rendimento totale per l'azionista (valore di 100 dollari investiti), rendimento dei
concorrenti scelti dalla societa', utile netto e misura scelta dalla societa'.

## Decisione

- Nuova fonte ufficiale `sec_pay`: elenco dei DEF 14A dal 2023, indice della cartella, file
  XBRL. Si leggono solo i fatti senza dimensioni (per l'anno in cui ci sono due capi azienda
  la tabella usa dimensioni e il dato resta vuoto). Migrazione 0021, tabelle `pay_filing` e
  `pay_fact` (solo aggiunta, vista "as of" per data di deposito).
- Prima lettura: solo la delega piu' recente (contiene gia' 3-5 anni); poi solo le deleghe
  nuove. Per ogni anno vale l'ultimo valore depositato.
- Motore `engines/fundamentals/pay.py` (modello 1.0): per ogni anno rendimento del titolo e
  dei concorrenti, variazione del compenso pagato e rapporto pagato/dichiarato. Giudizio
  "allineati" se in almeno il 75% degli anni compenso pagato e rendimento vanno nello stesso
  verso, "disallineati" se al massimo nel 25%, altrimenti "misti"; servono tre anni.
  Segnale "attenzione" se il pagato cumulato supera il dichiarato mentre il titolo ha fatto
  peggio dei concorrenti.
- API `GET /instruments/{id}/pay`, sezione "Compensi contro risultati" nella pagina del titolo,
  job notturno `pay`, comando `iip compensi`.
- Nessun cambio nella scheda di decisione (nessuna rigenerazione dei commenti AI).

## Conseguenze

- Il compenso pagato contiene le azioni ai prezzi di mercato: segue il titolo per
  costruzione, quindi un buon allineamento e' atteso. Conta soprattutto il contrario.
- Solo societa' USA: le estere (20-F) e le piccole esenti non hanno la tabella.
- Il formato reale dei file non e' stato provato dal contenitore di sviluppo (sec.gov non
  raggiungibile): da verificare sul PC.
