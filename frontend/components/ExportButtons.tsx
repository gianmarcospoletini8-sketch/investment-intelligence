"use client";

// Esporta la pagina (ADR 0130): PDF con la stampa del browser ("Salva come PDF") e tutte le
// tabelle visibili in un CSV per Excel. Nessun calcolo nuovo: esce quello che si vede.

import { useState } from "react";
import { useTr } from "@/components/LangProvider";
import { fileName, type Section, toCsv } from "@/lib/export";

function titleOf(table: HTMLTableElement): string {
  const section = table.closest("section, .card");
  const h = section?.querySelector("h2, h3");
  return h?.textContent?.trim() ?? "";
}

function rowsOf(table: HTMLTableElement): string[][] {
  return Array.from(table.rows).map((r) =>
    Array.from(r.cells).map(
      (c) => (c as HTMLElement).innerText ?? c.textContent ?? "",
    ),
  );
}

export default function ExportButtons() {
  const tr = useTr();
  const [empty, setEmpty] = useState(false);

  const csv = () => {
    const main = document.querySelector("main");
    if (!main) return;
    const tables = Array.from(main.querySelectorAll("table"));
    if (!tables.length) {
      setEmpty(true);
      window.setTimeout(() => setEmpty(false), 3000);
      return;
    }
    const sections: Section[] = tables.map((t) => ({
      title: titleOf(t),
      rows: rowsOf(t),
    }));
    const page =
      main.querySelector("h1")?.textContent?.trim() ?? document.title;
    const day = new Date().toISOString().slice(0, 10);
    const blob = new Blob([toCsv(sections, `${page} (${day})`)], {
      type: "text/csv;charset=utf-8",
    });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = fileName(page, day);
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <span className="export-buttons no-print">
      <button
        className="link small"
        title={tr("Stampa o salva come PDF", "Print or save as PDF")}
        onClick={() => window.print()}
      >
        PDF
      </button>
      <button
        className="link small"
        title={tr(
          "Tabelle della pagina in un file per Excel",
          "Page tables as an Excel file",
        )}
        onClick={csv}
      >
        Excel
      </button>
      {empty ? (
        <span className="small muted">
          {tr("nessuna tabella qui", "no table here")}
        </span>
      ) : null}
    </span>
  );
}
