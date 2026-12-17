# ADR 0090 — Arena: le modalita' contro indici e gestori professionali

Stato: accettata (passo M.2 delle modalita' guidate, ADR 0055; l'utente ha chiesto di
continuare e unire i passi successivi il 2026-12-17)

## Contesto

L'obiettivo dichiarato e' battere i migliori gestori. Serve un confronto onesto: stesso
periodo, stessa valuta, stesse imposte e gli stessi costi per tutti, con gestori veri e con
la statistica di quanti professionisti battono l'indice (S&P SPIVA).

## Decisione

- `config/arena.json`: gestori di paragone con prezzi gratuiti da Yahoo (Berkshire Hathaway,
  Fidelity Contrafund FCNTX, Growth Fund of America AGTHX, Dodge & Cox Stock DODGX,
  T. Rowe Price Growth Stock PRGFX, Vanguard PRIMECAP VPMCX, Fidelity Magellan FMAGX, ARK
  Innovation ARKK), aggiunti alla watchlist come riferimento; dati SPIVA fine 2025 con fonti.
- `engines/arena/compare.py`: livelli di fine mese in euro; periodo = mesi del riferimento
  (indice mondiale VWRL), tutto o gli ultimi N anni; chi non copre tutto il periodo e' escluso
  (non si accorcia il periodo per tutti); 10.000 EUR all'inizio, bollo 0,2% l'anno, imposta
  26% sul guadagno alla fine; rendimento annuo netto, calo massimo, rendimento delle due meta',
  differenza con il riferimento e se lo batte in entrambe le meta'.
- Concorrenti (`analysis/arena.py`): indici VWRL e SPY; modalita' Pilota (VWRL), Prudente
  60/30/10 (VWRL, IEF, GLD ribilanciata ogni mese), Nucleo + satellite (75% mondo al netto +
  25% curva della strategia promossa, parti tenute separate) solo se c'e' una strategia
  promossa; le quattro strategie della taratura storica piu' lunga (curve gia' al netto,
  ADR 0042, riportate a 10.000 EUR all'inizio del periodo); i professionisti.
- API `GET /api/v1/arena?anni=`; pagina "Arena" nel menu.

## Conseguenze

- I fondi americani non si possono comprare da un conto italiano: sono solo paragone. I loro
  prezzi Yahoo sono a rendimento totale e gia' al netto delle commissioni del fondo.
- Approssimazioni dichiarate: ribilanciamenti della Prudente senza imposte; curve al netto
  della taratura riportate a 10.000 EUR a meta' strada se il periodo comincia dopo l'inizio
  della taratura; titoli di Stato in euro approssimati con IEF.
- Sopravvivenza: i fondi scelti sono famosi oggi, quindi sono fra i sopravvissuti migliori
  (favorisce i professionisti, non noi). La statistica SPIVA invece include i fondi chiusi.
