# ADR 0092 — Promemoria delle modalità guidate e 13F automatici

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0055 (modalità guidate), 0090 (Arena), 0091 (Copia i maestri), 0027 (Telegram)

## Contesto

Le modalità guidate servono solo se ogni mese si fa davvero quello che dice il piano, e se si
viene a sapere quando una strategia entra o esce dal satellite. Anche i portafogli 13F dei
grandi gestori cambiano ogni trimestre: senza un nuovo scarico la strategia "Copia i maestri"
invecchia.

## Decisione

1. Nuovo job del worker `modes_notices` (anche nel fine settimana), solo con il bot Telegram
   configurato e gli avvisi accesi (`IIP_ALERTS_ENABLED`):
   - **cambio nel satellite**: confronta la strategia promossa di oggi (regole dell'ADR 0055)
     con quella vista l'ultima volta; se è promossa, tolta o sostituita manda subito un
     messaggio. Al primo controllo registra lo stato senza avvisare;
   - **"Cosa fare questo mese"**: alla prima esecuzione di ogni mese (ora di Roma) manda gli
     ordini del piano della modalità scelta (al massimo 8, gli altri nella pagina), gli avvisi
     e una pagella breve dall'Arena: la tua modalità, l'indice mondiale e il miglior fondo
     professionale, al netto di bollo e imposte, più quanti fondi la modalità ha battuto.
     Le modalità senza riga nell'Arena (Fattori, Cacciatore) ricevono il piano senza pagella;
     Nucleo + satellite senza strategia promossa usa la riga del Pilota automatico.
2. Lo stato (strategia vista, mese inviato) si salva in un `calc_run` `modalita_avvisi`: nessuna
   migrazione. Si salva solo quando qualcosa cambia; se l'invio fallisce non si registra, così
   si riprova al prossimo aggiornamento.
3. Nuovo job `masters_13f`: dopo ogni scadenza dei 13F (45 giorni dalla fine del trimestre:
   14 febbraio, 15 maggio, 14 agosto, 14 novembre, più 2 giorni di margine) riscarica i depositi
   nuovi, i ticker e i prezzi, se `iip maestri` è già stato lanciato almeno una volta (il primo
   scarico è lungo e resta a mano).
4. Comando `iip promemoria-mese [--invia]`: senza `--invia` mostra il messaggio senza
   registrare nulla; con `--invia` lo manda subito.

## Conseguenze

- Un messaggio al mese più quelli rari dei cambi di strategia: nessun costo AI.
- La pagella usa tutta la storia comune dell'Arena (almeno 3 anni), non l'ultimo mese: un mese
  da solo dice poco ed è soprattutto rumore.
- Il cambio di strategia dipende dalle tarature che si lanciano sul PC: senza nuove tarature non
  cambia nulla.
