# ADR 0136: Periodi dei grafici dei titoli

- Stato: accettata
- Data: 2026-12-24

## Contesto

Il grafico del prezzo mostrava un periodo fisso (2 anni) e l'analisi tecnica 3 anni. L'utente
vuole scegliere 1 giorno, 1 settimana, 1 mese, 6 mesi, da 1 a 10 anni, oppure due date.
Il database contiene solo chiusure giornaliere, e quelle di Tiingo non sono rettificate: su
più anni un frazionamento (Nvidia 10 per 1, giugno 2024) sembrerebbe un crollo del 90%.

## Decisione

- La pagina carica una volta 10 anni di chiusure e taglia il periodo nel browser. Con una data
  "dal" più vecchia si carica tutto lo storico salvato. I periodi pronti si contano
  all'indietro dall'ultimo prezzo disponibile.
- `GET /instruments/{id}/prices` riporta i prezzi non rettificati alla scala di oggi con gli
  split noti alla data (`split_adjusted_closes`, già usata per il beta) ed elenca quelli
  applicati. I dividendi restano esclusi. Se la rettifica è sconosciuta o mista si mostra il
  dato della fonte con un avviso.
- 1 giorno e 1 settimana: `GET /instruments/{id}/intraday` scarica da Yahoo (yfinance) punti
  da 5 e 30 minuti quando l'utente apre il grafico, con una memoria di 5 minuti. **Non si
  salvano** e nessun calcolo li usa. Orari mostrati in ora italiana.
- Se Yahoo non risponde, 1 settimana mostra le chiusure giornaliere; 1 giorno mostra l'errore.
- Nella vista storica ("Dati noti al") 1 giorno è disattivato e 1 settimana usa le chiusure.
- L'analisi tecnica ha lo stesso selettore da 1 mese in su, perché gli indicatori sono sulle
  chiusure. Si scarica almeno un anno in più del periodo mostrato, per avere già la media a
  200 sedute.
- Il selettore (`components/PeriodPicker.tsx`) e' riusato nel grafico della liquidita' delle
  banche centrali (pagina Regimi), da 1 mese in su perche' i dati sono settimanali.

## Conseguenze

- Il periodo massimo dipende dallo storico salvato (`IIP_HISTORY_YEARS`, 10 anni): se è più
  corto, la pagina lo dice.
- Yahoo è una fonte non ufficiale e in ritardo: il grafico di 1 giorno non serve per operare.
- Il prezzo scritto a mano in una nota sul grafico non viene corretto per gli split successivi.
