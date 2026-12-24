import { test } from "node:test";
import assert from "node:assert/strict";
import { ownAxes } from "./axes.ts";

test("ownAxes: chi scrive nel layout non tocca l'asse condiviso", () => {
  const shared: { gridcolor: string; type?: string } = { gridcolor: "#eee" };
  const out = ownAxes({ height: 300, xaxis: shared, yaxis2: shared });
  out.xaxis.type = "category";
  assert.equal(shared.type, undefined);
  assert.equal(out.yaxis2.type, undefined);
  assert.equal(out.xaxis.gridcolor, "#eee");
  assert.equal(out.height, 300);
});
