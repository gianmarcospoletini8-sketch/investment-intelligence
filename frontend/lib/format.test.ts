import { test } from "node:test";
import assert from "node:assert/strict";
import { amount, money, multiple, num, pct } from "./format.ts";

test("formattazione all'italiana come nel pacchetto di evidenze", () => {
  assert.equal(pct(0.0844), "8,4%");
  assert.equal(pct(-0.3333), "-33,3%");
  assert.equal(money(182.351, "USD"), "182,35\u00a0USD");
  assert.equal(money(1234.5, "EUR"), "1.234,50\u00a0EUR");
  assert.equal(amount(391_035_000_000, "USD"), "391,04\u00a0mld\u00a0USD");
  assert.equal(amount(15_400_000_000), "15,40\u00a0mld");
  assert.equal(multiple(24.31), "24,3x");
  assert.equal(num(null), "n.d.");
  assert.equal(pct(Number.NaN), "n.d.");
});
