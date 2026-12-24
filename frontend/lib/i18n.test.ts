import { test } from "node:test";
import assert from "node:assert/strict";
import { activeHref, NAV, NAV_GROUPS, parseLang, pick } from "./i18n.ts";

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

test("menu: gruppi con nome in entrambe le lingue e chiavi uniche", () => {
  assert.equal(new Set(NAV_GROUPS.map((g) => g.key)).size, NAV_GROUPS.length);
  for (const g of NAV_GROUPS) {
    assert.ok(g.it.length > 0 && g.en.length > 0 && g.items.length > 0);
  }
});

test("activeHref: pagina aperta, sottopagine e titoli", () => {
  assert.equal(activeHref("/"), "/");
  assert.equal(activeHref("/titolo/AAPL"), "/");
  assert.equal(activeHref("/strategie/momentum"), "/strategie");
  assert.equal(activeHref("/portafogli"), "/portafogli");
  assert.equal(activeHref("/portafogli-altro"), null);
});
