# ADR 0005: universo point-in-time ricostruito da eventi

- Stato: accettata (6 dicembre 2026)

## Contesto
Le fonti gratuite non offrono l'elenco storico dei titoli quotati, ne' le composizioni
storiche degli indici. Senza, i backtest vedono solo i "sopravvissuti".

## Decisione
L'universo e' una sequenza di eventi di sola aggiunta (`listing_event`), ognuno con
`known_at`:
- `listed` / `delisted` da fonti ufficiali con data: ESMA FIRDS (ammissione, primo giorno di
  negoziazione, cessazione) e moduli SEC 25 / 25-NSE;
- `seen` / `missing` dal confronto tra istantanee giornaliere degli elenchi correnti
  (SEC `company_tickers_exchange.json`, file completi FIRDS). `missing` ha sempre data stimata.

L'universo a una data T e' calcolato solo con gli eventi noti a T. A parita' di data,
l'evento ufficiale prevale su quello dedotto dall'istantanea. I backtest useranno universi
definiti da regole (es. le N societa' piu' grandi a quella data) invece di indici storici.

## Conseguenze
Dal primo giorno di raccolta in avanti l'universo e' completo; prima dipende dallo storico
conservato da ESMA e SEC. I prezzi storici dei titoli delistati possono mancare: ogni
backtest dichiara la copertura. Un modulo 25 riferito a un'altra classe di titoli puo'
escludere per errore un titolo fino all'istantanea successiva.
