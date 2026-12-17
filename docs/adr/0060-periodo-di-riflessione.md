# ADR 0060 — Periodo di riflessione per gli acquisti fuori piano

- Stato: accettata
- Data: 2026-12-17
- Collegate: ADR 0028 (diario e portafoglio simulato), ADR 0030 (piano d'azione), ADR 0054 (errori ricorrenti)

## Contesto

La checklist (N3) chiede che un acquisto fuori piano venga registrato solo dopo 48 ore di
attesa, per frenare gli acquisti d'impulso (uno degli errori che il diario gia' riconosce).

## Decisione

- Fuori piano (funzione pura `engines/paper/cooling.off_plan_reasons`): un "compro" quando il
  titolo non ha una scheda, la scheda non e' valutabile o il suo piano non dice "compra".
- Un "compro" fuori piano non diventa decisione: si salva una riga di diario di tipo
  `attesa`, con tesi, condizioni e importo simulato richiesto (colonna `wait`, migrazione
  0016 che allarga i tipi ammessi del diario). Nessun ordine simulato.
- Dopo `IIP_COOLING_OFF_HOURS` ore (48; 0 spegne) si puo':
  - confermare: si registra la decisione col prezzo e la scheda di quel momento, con
    `parent_id` = attesa, e l'eventuale acquisto simulato;
  - lasciar perdere: riga `annullata` con `parent_id` = attesa.
  Prima delle 48 ore la conferma e' rifiutata.
- Avviso Telegram `riflessione` quando l'attesa finisce, una volta per attesa.
- Pagina Diario: sezione "Acquisti in riflessione" con stato, motivi e pulsanti; dopo
  l'invio del modulo, un avviso dice fino a quando dura l'attesa.
- Vendite, "non compro", "aspetto" e acquisti nel piano non aspettano.
- Il diario resta solo aggiunta: nessuna riga si modifica.

## Conseguenze

- Il prezzo della decisione e' quello della conferma, non di quando e' nata l'idea: il
  confronto col benchmark parte dalla decisione vera.
- Le attese non confermate restano visibili come storia degli impulsi evitati.
