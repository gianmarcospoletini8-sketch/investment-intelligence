# ADR 0150 — Nuovo aspetto dell'interfaccia e menu laterale

- Stato: accettata
- Data: 2026-12-24
- Collegate: ADR 0120 (lingue), 0130 (esportazione), 0131 (telefono), 0136 (periodi dei grafici)

## Contesto

L'utente ha chiesto una schermata più curata. Il menu era cresciuto fino a 30 link in fila,
quattro righe in cima a ogni pagina; riquadri, tabelle e pulsanti avevano tutti lo stesso peso.

## Decisione

1. **Menu laterale** (`components/SideNav.tsx`): le stesse 30 pagine in sei gruppi per scopo
   (`NAV_GROUPS` in `lib/i18n.ts`). I gruppi si aprono e chiudono, la scelta resta nel browser
   e il gruppo della pagina aperta è sempre visibile. Sotto i 1000 px diventa un pulsante "Menu".
2. **Stile in un solo file** (`app/globals.css`): colori, raggi, ombre e caratteri sono
   variabili; le pagine usano le classi già esistenti. I colori delle etichette sulla natura del
   dato e delle serie dei grafici non cambiano significato.
3. **Caratteri inclusi nel programma** (Inter e Schibsted Grotesk, licenza OFL, pacchetti
   `@fontsource-variable`): nessuna richiesta a siti esterni quando si apre una pagina.
4. Le scelte fra poche voci (`.seg`) indicano quella attiva con `aria-pressed`, non più con il
   pulsante disabilitato.
5. Una tabella più larga del suo riquadro scorre dentro il riquadro.

## Difetti corretti lungo la strada

- **Grafici come linee rette.** Plotly scrive il tipo di asse nell'oggetto ricevuto; nove
  grafici passavano l'oggetto condiviso `AXIS`, così le categorie di uno finivano negli altri e
  il prezzo di un titolo poteva apparire come una retta. `lib/axes.ts` ora copia gli assi.
- **Tabella degli scenari DCF.** Mancava la cella "Crescita perpetua": ROIC terminale e valore
  terminale comparivano una colonna più a sinistra. I calcoli erano giusti.
- La valuta non va più a capo rispetto al suo numero.

## Conseguenze

Solo interfaccia: nessuna migrazione, nessun calcolo cambiato. Tema scuro non incluso: i
colori dei grafici sono scritti nei singoli componenti e andrebbero prima raccolti.
