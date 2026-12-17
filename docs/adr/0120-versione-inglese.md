# ADR 0120 — Versione inglese dell'interfaccia (prima parte)

Stato: accettata (2026-12-17)

## Contesto
La checklist (N8) chiede una versione inglese, utile se la piattaforma un giorno sara'
usata da altri. L'interfaccia ha decine di pagine scritte in italiano direttamente nel codice.

## Decisione
- Niente libreria esterna: `lib/i18n.ts` (funzioni pure `parseLang`, `pick`, voci del menu
  nelle due lingue) e `components/LangProvider.tsx` (lingua nella memoria del browser,
  `useTr()` che restituisce `tr("italiano", "English")`). Italiano predefinito; il pulsante
  EN/IT nell'intestazione cambia lingua e aggiorna l'attributo `lang` della pagina.
- Le due versioni di ogni testo stanno una accanto all'altra nel componente: chi modifica una
  frase vede subito anche l'altra.
- Prima parte tradotta: intestazione e menu, ricerca rapida, avvertenza finale, pagina
  Titoli (sezioni principali), pagina Oggi, cornice della guida al primo avvio.
- Restano in italiano per ora: le altre pagine (si traducono una alla volta con `useTr`) e i
  testi prodotti dal server (note, avvisi, commenti AI, passi della guida). I numeri restano
  nel formato italiano.

## Conseguenze
- Nessun cambiamento al backend. Una pagina non ancora tradotta resta leggibile in italiano.
