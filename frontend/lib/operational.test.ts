import { test } from "node:test";
import assert from "node:assert/strict";
import { parseNumber } from "./operational.ts";

test("numeri scritti all'italiana o all'inglese", () => {
  assert.equal(parseNumber("12,5"), 12.5);
  assert.equal(parseNumber("1.234,50"), 1234.5);
  assert.equal(parseNumber("1.234"), 1234);
  assert.equal(parseNumber("12.5"), 12.5);
  assert.equal(parseNumber(" 98 "), 98);
  assert.equal(parseNumber(""), null);
  assert.equal(parseNumber("abc"), null);
  assert.equal(parseNumber("1,2,3"), null);
});
