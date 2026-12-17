import { test } from "node:test";
import assert from "node:assert/strict";
import { NAV, parseLang, pick } from "./i18n.ts";

test("parseLang: solo 'en' cambia lingua", () => {
  assert.equal(parseLang("en"), "en");
  assert.equal(parseLang("it"), "it");
  assert.equal(parseLang(null), "it");
  assert.equal(parseLang("fr"), "it");
});

test("pick sceglie il testo della lingua", () => {
  assert.equal(pick("it", "Oggi", "Today"), "Oggi");
  assert.equal(pick("en", "Oggi", "Today"), "Today");
});

test("menu: indirizzi unici e testi in entrambe le lingue", () => {
  const hrefs = NAV.map(([h]) => h);
  assert.equal(new Set(hrefs).size, hrefs.length);
  for (const [, it, en] of NAV) {
    assert.ok(it.length > 0 && en.length > 0);
  }
});
