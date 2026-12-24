/** Copia gli assi di un layout. Plotly scrive il tipo trovato (date, categorie) dentro l'oggetto
 * ricevuto: con AXIS condiviso, il tipo di un grafico finiva negli altri e il prezzo diventava
 * una retta di categorie (ADR 0150). */
export function ownAxes<T extends object>(layout: T): T {
  return Object.fromEntries(
    Object.entries(layout).map(([k, v]) => [k, /^[xy]axis\d*$/.test(k) && v ? { ...(v as object) } : v]),
  ) as T;
}
