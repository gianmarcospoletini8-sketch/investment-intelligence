# ADR 0072 — Nuovi rischi nel 10-K

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0004 (Python calcola, Claude interpreta), ADR 0056 (consumo AI)

## Contesto

La checklist (N4) chiede quali rischi la societa' ha aggiunto nella sezione "Risk Factors"
del 10-K rispetto all'anno prima, riassunti con Claude Haiku.

## Decisione

- Nuova fonte ufficiale `sec_risks`: il documento principale di ogni 10-K, ridotto a testo con
  la libreria standard; si prende il tratto tra "Item 1A Risk Factors" e "Item 1B/1C/2" piu'
  lungo (per saltare l'indice); paragrafi di almeno 25 parole, al massimo 400.
- Migrazione 0019: tabella `risk_section` (paragrafi in jsonb, solo aggiunta) e nuovo tipo
  `rischi` tra i testi AI.
- Python confronta gli ultimi due 10-K (`engines/fundamentals/risks.py`, modello 1.0): un
  paragrafo e' nuovo se nessun paragrafo dell'anno prima ha somiglianza di Jaccard >= 0,5
  sulle sequenze di 5 parole; tolto nel senso opposto.
- Claude Haiku (`ai_model_news`, ragionamento spento, sforzo basso) riceve solo i paragrafi
  nuovi (al massimo 15, 700 caratteri ciascuno) e restituisce fino a 5 rischi con i numeri dei
  paragrafi. Una sola chiamata per coppia di 10-K, con il controllo del limite mensile.
- Primo giro: gli ultimi due 10-K; poi solo i nuovi (uno l'anno per titolo).
- Job notturno `risks`, comando `iip rischi [TITOLO ...] [--ai]`, API
  `GET /instruments/{id}/risks`, scheda nella pagina del titolo con il riassunto e i paragrafi
  originali.

## Conseguenze

- Costo stimato: pochi centesimi l'anno (un 10-K per titolo).
- I 20-F (emittenti esteri) non sono letti: i rischi stanno nell'Item 3.D con un formato diverso.
- Se il documento ha una struttura insolita la sezione puo' non essere trovata: la riga resta
  salvata con la nota e la scheda dice "non valutabile".
