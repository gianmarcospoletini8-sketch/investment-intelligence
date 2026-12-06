# Regole sui dati

## Metadati obbligatori

Ogni valore numerico (tabella `fact`, `price_bar`, `corporate_action`) ha: fonte (`source_id`,
`source_ref`), data di acquisizione (`retrieved_at`), data da cui era noto (`known_at`),
unita' e valuta, periodo di riferimento, natura. I vincoli del database rifiutano le righe
incomplete; le tabelle sono di sola aggiunta (un trigger blocca UPDATE e DELETE).

## Natura del dato

| Valore | Significato | Fonti ammesse |
| --- | --- | --- |
| `official` | pubblicato da un'autorita' | solo fonti di livello `official` |
| `observed` | dato di mercato o di fornitore | qualsiasi |
| `estimate` | stima | qualsiasi |
| `assumption` | ipotesi | utente, modelli |
| `forecast` | previsione | qualsiasi |
| `derived` | calcolato dalla piattaforma | richiede un `calc_run` |

## Regole su `known_at` (prevenzione del look-ahead bias)

| Fonte | Regola | Motivo |
| --- | --- | --- |
| SEC EDGAR | inizio del giorno successivo alla data di deposito, ora di New York | un deposito arrivato dopo la chiusura non deve entrare nei segnali di quel giorno |
| FRED/ALFRED | inizio del giorno successivo a `realtime_start` | stesso principio, con le versioni storiche dei dati |
| BCE tassi di riferimento | ore 16:00 di Francoforte del giorno del fixing | orario di pubblicazione dichiarato dalla BCE |
| Prezzi giornalieri | inizio del giorno successivo alla seduta, ora di New York | il prezzo di chiusura e' noto solo a fine seduta |
| Bilanci senza data di deposito | ipotesi: fine periodo + 90 giorni (annuale) o + 45 (trimestrale), con `known_at_is_estimated = true` | prudenza |

## Ipotesi numeriche (modificabili)

| Parametro | Valore | Dove |
| --- | --- | --- |
| Tolleranza tra chiusure di due fonti | 0,5% | `dal/reconcile.py` |
| Variazione giornaliera sospetta senza split | 50% | `dal/validation.py` |
| Pesi del punteggio di qualita' | vedi tabella sotto | `dal/quality.py` |

## Punteggio di qualita'

`q = peso_natura x peso_fonte x fattore_concordanza x fattore_eta x fattore_known_at`, limitato a [0, 1].

- Natura: official 1,0; observed 0,9; derived 0,9; estimate 0,6; forecast 0,4; assumption 0,3.
- Fonte: official 1,0; third_party 0,85; unofficial 0,6.
- Concordanza: 0 fonti concordi (contraddetto) 0,5; solo questa fonte 0,8; due o piu' 1,0.
- Eta': si dimezza ogni 365 giorni senza aggiornamento.
- `known_at` stimato: 0,9.

I pesi sono ipotesi di lavoro: servono a far scendere la confidenza delle analisi su dati deboli,
non a sostituire il giudizio.
