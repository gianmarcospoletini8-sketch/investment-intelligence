import { test } from "node:test";
import assert from "node:assert/strict";
import { cutTrace, dayOf, traceDays, usefulPresets } from "./traces.ts";

test("giorno di mesi, giorni e orari", () => {
  assert.equal(dayOf("2026-12"), "2026-12-01");
  assert.equal(dayOf("2026-12-23T22:00:00Z"), "2026-12-23");
  assert.equal(dayOf("gen"), null);
  assert.equal(dayOf(3), null);
});

test("taglia insieme x, y, testi e colori e lascia stare il resto", () => {
  const t = {
    x: ["2025-01-31", "2025-02-28", "2025-03-31"],
    y: [1, null, 3],
    text: ["a", "b", "c"],
    marker: { color: ["r", "g", "b"], size: 8 },
    name: "abc",
  };
  const out = cutTrace(t, { from: "2025-02-01", to: "9999" });
  assert.deepEqual(out, {
    x: ["2025-02-28", "2025-03-31"],
    y: [null, 3],
    text: ["b", "c"],
    marker: { color: ["g", "b"], size: 8 },
    name: "abc",
  });
  assert.equal(t.x.length, 3); // l'originale non cambia
  const months = { x: ["gen", "feb"], y: [1, 2] };
  assert.equal(cutTrace(months, { from: "2025", to: "9999" }), months);
});

test("solo i periodi utili per lo storico disponibile", () => {
  const monthly = Array.from({ length: 31 }, (_, i) => `${2024 + Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, "0")}`);
  // 2 anni e mezzo di dati mensili: un mese avrebbe due punti, tre anni sono piu' dello storico.
  assert.deepEqual(usefulPresets(traceDays([{ x: monthly }])), ["6m", "1a", "2a", "max"]);
  assert.deepEqual(usefulPresets([]), ["max"]);
});
