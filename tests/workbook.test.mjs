import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { archive } from "../docs/workbook.mjs";

function example() {
  const bytes=readFileSync(new URL("../docs/prices.xlsx",import.meta.url));
  return bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);
}

test("read embedded workbook and its worksheet offline",async()=>{
  const zip=archive(example());
  assert.match(await zip.read("xl/workbook.xml"), /sheet /);
  assert.match(await zip.read("xl/worksheets/sheet1.xml"), /price_rub/);
  assert.ok(zip.has("xl/_rels/workbook.xml.rels"));
  await assert.rejects(zip.read("unknown.xml"));
});

test("incomplete or unrelated files cannot be applied",()=>{
  assert.throws(()=>archive(new ArrayBuffer(17)));
  assert.throws(()=>archive(example().slice(0,-1)));
  assert.throws(()=>archive(new ArrayBuffer(1_000_001)));
});
