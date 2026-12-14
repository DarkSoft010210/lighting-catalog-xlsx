// Read the three-column price template in memory. This is intentionally a small
// XLSX subset, not a general workbook converter. No scripts, links or formulas run.
const invalid = () => { throw new Error("Не удалось прочитать XLSX. Сохраните копию исходного шаблона или выберите CSV."); };
const decode = bytes => new TextDecoder("utf-8",{fatal:true}).decode(bytes);
const MAX_XML = 3_000_000;

function crc32(bytes) {
  let bits = -1;
  for (const byte of bytes) {
    bits ^= byte;
    for (let k=0;k<8;k++) bits=(bits>>>1)^((bits&1)?0xedb88320:0);
  }
  return (bits ^ -1) >>> 0;
}

async function unpack(input, length, method) {
  if (length > MAX_XML) invalid();
  if (method === 0) return input;
  if (method !== 8) invalid();
  let inflater;
  try { inflater = new DecompressionStream("deflate-raw"); }
  catch { throw new Error("В этом браузере для предпросмотра сохраните прайс в CSV."); }
  const stream = new Blob([input]).stream().pipeThrough(inflater).getReader();
  const data = new Uint8Array(length);
  let offset=0;
  try {
    for (;;) {
      const {done,value}=await stream.read();
      if (done) break;
      if (offset+value.length>length) invalid();
      data.set(value,offset);
      offset+=value.length;
    }
  } finally { await stream.cancel().catch(()=>{}); }
  if (offset !== length) invalid();
  return data;
}

export function archive(buffer) {
  const view=new DataView(buffer);
  const bytes=new Uint8Array(buffer);
  const u16=i=>view.getUint16(i,true);
  const u32=i=>view.getUint32(i,true);
  if (bytes.length>1_000_000 || bytes.length<22) invalid();
  let end=bytes.length-22;
  const limit=Math.max(0,end-65535);
  while (end>=limit && (u32(end)!==0x06054b50 || end+22+u16(end+20)!==bytes.length)) end--;
  if (end<limit || u16(end+4) || u16(end+6)) invalid();
  const count=u16(end+10);
  if (!count || count>120 || count!==u16(end+8)) invalid();
  let offset=u32(end+16);
  if (offset+u32(end+12)!==end) invalid();
  const entries=new Map();
  for (let i=0;i<count;i++) {
    if (offset+46>end || u32(offset)!==0x02014b50 || u16(offset+8)&1) invalid();
    const length=u16(offset+28);
    const name=decode(bytes.subarray(offset+46,offset+46+length));
    if (entries.has(name)) invalid();
    entries.set(name,{ packed:u32(offset+20), length:u32(offset+24), method:u16(offset+10),
      hash:u32(offset+16), start:u32(offset+42) });
    offset+=46+length+u16(offset+30)+u16(offset+32);
  }
  if (offset!==end) invalid();
  return {
    has:name=>entries.has(name),
    async read(name) {
      if (!entries.has(name)) invalid();
      const {packed,length,method,hash,start}=entries.get(name);
      if (start+30>end || u32(start)!==0x04034b50 || u16(start+8)!==method) invalid();
      const begin=start+30+u16(start+26)+u16(start+28);
      if (begin+packed>end || length>MAX_XML) invalid();
      const data=await unpack(bytes.subarray(begin,begin+packed),length,method);
      if (data.length!==length || crc32(data)!==hash) invalid();
      return decode(data);
    }
  };
}

const tags=(root,name)=>Array.from(root.getElementsByTagNameNS("*",name));
const text=element=>tags(element,"t").map(t=>t.textContent).join("");
const attribute=(el,key)=>el.getAttribute(key)??"";
async function xml(zip,path) {
  const source=await zip.read(path);
  if (/<!DOCTYPE|<!ENTITY/i.test(source)) invalid();
  const result=new DOMParser().parseFromString(source,"application/xml");
  if (tags(result,"parsererror").length) invalid();
  return result;
}

export async function priceTable(buffer) {
  const zip=archive(buffer);
  const book=await xml(zip,"xl/workbook.xml");
  const sheets=tags(book,"sheet");
  if (sheets.length!==1) throw new Error("В прайсе должен быть один лист.");
  const ref=Array.from(sheets[0].attributes).find(a=>a.localName==="id")?.value;
  const links=await xml(zip,"xl/_rels/workbook.xml.rels");
  const link=tags(links,"Relationship").find(r=>attribute(r,"Id")===ref);
  if (!link || attribute(link,"TargetMode")==="External") invalid();
  const path=attribute(link,"Target").replace(/^\/?xl\//,"");
  if (!/^worksheets\/[A-Za-z0-9_-]+\.xml$/.test(path)) invalid();
  const document=await xml(zip,"xl/"+path);
  const shared=zip.has("xl/sharedStrings.xml") ?
    tags(await xml(zip,"xl/sharedStrings.xml"),"si").map(text) : [];
  const sheetRows=tags(document,"row");
  if (sheetRows.length>5001) throw new Error("Допустимо до 5 000 строк.");
  const rows=[];
  let previous=0;
  for (const row of sheetRows) {
    const number=Number(attribute(row,"r"));
    if (!Number.isInteger(number) || number<=previous || number>5001) invalid();
    previous=number;
    const values=["","",""];
    const seen=new Set();
    for (const cell of tags(row,"c")) {
      const address=attribute(cell,"r");
      const match=/^([A-C])([1-9]\d*)$/.exec(address);
      if (!match || Number(match[2])!==number || seen.has(address)) {
        throw new Error("Нужны только три столбца шаблона — A, B и C.");
      }
      seen.add(address);
      if (tags(cell,"f").length) throw new Error("Ячейка "+address+" содержит формулу. Вставьте только значения.");
      const kind=attribute(cell,"t");
      const value=tags(cell,"v")[0]?.textContent??"";
      let field;
      if (kind==="inlineStr") field=text(cell);
      else if (kind==="s") {
        if (!/^\d+$/.test(value) || shared[Number(value)] == null) invalid();
        field=shared[Number(value)];
      } else if (kind==="" || kind==="n" || kind==="str") field=value;
      else throw new Error("Проверьте значение в ячейке "+address+".");
      if (field.length>60 || /[,;"\r\n]/.test(field)) invalid();
      values[match[1].charCodeAt(0)-65]=field.trim();
    }
    rows[number-1]=values.some(Boolean) ? values.join(",") : "";
  }
  return rows.join("\n");
}
