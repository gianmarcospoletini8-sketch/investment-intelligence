import { test } from "node:test";
import assert from "node:assert/strict";
import { GLOSSARY, findTerms } from "./glossary.ts";

test("trova i termini presenti, parole corte solo intere", () => {
  const ids = findTerms("Il ROIC supera il WACC; P/E 18x. Impacchettato.").map((t) => t.id);
  assert.deepEqual(ids, ["roic", "wacc", "pe"]);
  assert.equal(findTerms("impacchettato").length, 0);
  assert.ok(findTerms("Un PAC mensile").some((t) => t.id === "pac"));
});

test("id unici e testi non vuoti", () => {
  const ids = GLOSSARY.map((g) => g.id);
  assert.equal(new Set(ids).size, ids.length);
  for (const g of GLOSSARY) assert.ok(g.text.length > 20 && g.match.length > 0);
});
