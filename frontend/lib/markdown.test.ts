import { test } from "node:test";
import assert from "node:assert/strict";
import { parseBlocks, spans } from "./markdown.ts";

test("titoli, paragrafi ed elenchi", () => {
  const b = parseBlocks("## In breve\n\nRiga uno\nriga due.\n\n1. primo\n2. secondo\n   continua\n- punto\n\n### Sotto");
  assert.deepEqual(b, [
    { kind: "h2", text: "In breve" },
    { kind: "p", text: "Riga uno riga due." },
    { kind: "ol", items: ["primo", "secondo continua"] },
    { kind: "ul", items: ["punto"] },
    { kind: "h3", text: "Sotto" },
  ]);
});

test("grassetto senza HTML", () => {
  assert.deepEqual(spans("a **b** <c>"), [
    { bold: false, text: "a " },
    { bold: true, text: "b" },
    { bold: false, text: " <c>" },
  ]);
});
