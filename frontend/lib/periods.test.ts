import { test } from "node:test";
import assert from "node:assert/strict";
import { PERIODS, indexRange, monthsBefore, reversed, romeTime, windowFor } from "./periods.ts";

test("periodi da 1 giorno a tutta la storia", () => {
  assert.deepEqual(
    PERIODS.map((p) => p.label),
    ["1g", "1sett", "1m", "6m", "1a", "2a", "3a", "4a", "5a", "6a", "7a", "8a", "9a", "10a", "Max"],
  );
});

test("mesi all'indietro, con mesi corti e anni bisestili", () => {
  assert.equal(monthsBefore("2026-03-31", 1), "2026-02-28");
  assert.equal(monthsBefore("2024-02-29", 12), "2023-02-28");
  assert.equal(monthsBefore("2026-01-15", 6), "2025-07-15");
  assert.equal(monthsBefore("2026-12-23", 120), "2016-12-23");
});

test("intervallo dei periodi pronti e delle date scritte", () => {
  assert.deepEqual(windowFor({ preset: "1s" }, "2026-01-02"), { from: "2025-12-26", to: "2026-01-02" });
  assert.deepEqual(windowFor({ preset: "2a" }, "2026-12-23"), { from: "2024-12-23", to: "2026-12-23" });
  assert.deepEqual(windowFor({ preset: "max" }, "2026-12-23"), { from: "0000", to: "9999" });
  const dates = ["2020-01-02", "2020-01-03", "2020-01-06"];
  assert.deepEqual(indexRange(dates, windowFor({ from: "2020-01-03", to: "" }, "2020-01-06")), [1, 3]);
  assert.deepEqual(indexRange(dates, windowFor({ from: "", to: "2020-01-05" }, "2020-01-06")), [0, 2]);
  assert.deepEqual(indexRange(dates, windowFor({ from: "2021-01-01", to: "" }, "2020-01-06")), [0, 0]);
  // Un anno scritto a meta' (0002) non conta ancora come data.
  assert.deepEqual(indexRange(dates, windowFor({ from: "0002-01-03", to: "" }, "2020-01-06")), [0, 3]);
});

test("date in ordine sbagliato", () => {
  assert.equal(reversed({ from: "2026-02-01", to: "2026-01-01" }), true);
  assert.equal(reversed({ from: "2026-02-01", to: "" }), false);
  assert.equal(reversed({ preset: "1a" }), false);
});

test("ora italiana, anche con l'ora legale", () => {
  assert.equal(romeTime("2026-12-23T14:30:00Z"), "2026-12-23 15:30");
  assert.equal(romeTime("2026-07-01T13:30:00Z"), "2026-07-01 15:30");
});
