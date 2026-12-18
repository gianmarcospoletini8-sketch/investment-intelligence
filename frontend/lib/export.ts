// Esportazione delle tabelle della pagina (ADR 0130): un file CSV che Excel apre con
// separatore ";" e virgola decimale, come nelle impostazioni italiane.

export interface Section {
  title: string;
  rows: string[][];
}

export const SEP = ";";

/** Campo CSV: tra virgolette se contiene separatore, virgolette o a capo. */
export function cell(value: string): string {
  const v = value.replace(/\s+/g, " ").trim();
  return /[";]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v;
}

/** Tutte le sezioni in un unico CSV, separate da una riga vuota e dal titolo. Il BOM
 * iniziale fa leggere a Excel le lettere accentate. */
export function toCsv(sections: Section[], header?: string): string {
  const lines: string[] = [];
  if (header) lines.push(cell(header), "");
  sections.forEach((s, i) => {
    if (i > 0) lines.push("");
    if (s.title) lines.push(cell(s.title));
    for (const r of s.rows) lines.push(r.map(cell).join(SEP));
  });
  return "\uFEFF" + lines.join("\r\n") + "\r\n";
}

/** Nome del file dal titolo della pagina e dalla data. */
export function fileName(title: string, day: string): string {
  const slug =
    title
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || "pagina";
  return `${slug}-${day}.csv`;
}
