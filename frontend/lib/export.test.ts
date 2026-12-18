import { test } from "node:test";
import assert from "node:assert/strict";
import { cell, fileName, toCsv } from "./export.ts";

test("cell mette tra virgolette solo quando serve", () => {
  assert.equal(cell("AAPL"), "AAPL");
  assert.equal(cell("12,5%"), "12,5%");
  assert.equal(cell("a;b"), '"a;b"');
  assert.equal(cell('di "qualita"'), '"di ""qualita"""');
  assert.equal(cell("due\nrighe"), "due righe");
});

test("toCsv unisce le sezioni con titolo e BOM", () => {
  const out = toCsv(
    [
      { title: "Titoli", rows: [["Id", "Prezzo"], ["AAPL", "190,5"]] },
      { title: "ETF", rows: [["VWRL", "120"]] },
    ],
    "Pagina Oggi",
  );
  assert.ok(out.startsWith("\uFEFFPagina Oggi\r\n\r\nTitoli\r\nId;Prezzo\r\nAAPL;190,5\r\n\r\nETF"));
});

test("fileName senza accenti ne' simboli", () => {
  assert.equal(fileName("Qualità dei bilanci: AAPL", "2026-12-18"), "qualita-dei-bilanci-aapl-2026-12-18.csv");
  assert.equal(fileName("???", "2026-12-18"), "pagina-2026-12-18.csv");
});
