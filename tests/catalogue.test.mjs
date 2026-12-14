import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { encodeList, filterItems, preview, quote, selection, spreadsheet } from "../docs/catalogue.mjs";

const data = path => readFileSync(new URL("../docs/" + path, import.meta.url), "utf8");
const catalogue = JSON.parse(data("catalog.json"));

test("filters combine availability, Cyrillic search, articles and price order", () => {
  const filters = { kind: "floor", query: "", sort: "price", available: true };
  assert.deepEqual(filterItems(catalogue, filters).map(p => p.sku), ["F03", "F08"]);
  assert.equal(filterItems(catalogue, { ...filters, query: "f08 черный" })[0].model, "Дуэт");
  assert.equal(catalogue[0].sku, "T01");
});

test("stock and price preview is all-or-nothing and leaves the catalogue alone", () => {
  const changes = preview(data("updates.csv"), catalogue);
  assert.equal(changes.length, 3);
  assert.equal(changes[0].price_rub, 11800);
  assert.equal(catalogue[0].price_rub, 12400);
  const text = '\ufeff"stock";"sku";"price_rub"\r\n"8";"t01";"12400"';
  assert.deepEqual(preview(text, catalogue), []);
  for (const bad of ["T01,42,1", "XX,2,1", "T04,0,1", "F08,1.3,1", "P02,100,-4", "T04,3,2,1"]) {
    assert.throws(() => preview("sku,price_rub,stock\nT01,450,2\n" + bad, catalogue), /Строка 3/);
  }
  assert.throws(() => preview("sku,sku,stock\nT01,2,2", catalogue), /заголовок/);
});

test("shareable lists carry valid quantities but no address, price or client details", () => {
  const result = selection("T01:2,P02:1", catalogue);
  assert.equal(result.adjusted, false);
  assert.equal(encodeList(result.chosen), "T01:2,P02:1");
  const invalid = selection("T01:99,T01:1,F06:2,F08:1.9,unknown:3", catalogue);
  assert.equal(invalid.adjusted, true);
  assert.equal(encodeList(invalid.chosen), "T01:8");
  assert.equal(quote(catalogue, result.chosen).total_rub, 43700);
  assert.match(spreadsheet(catalogue, result.chosen), /"2";"12400";"24800"/);
});
