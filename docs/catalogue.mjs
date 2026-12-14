// Pure catalogue operations shared by the public preview and the local API client.
export const kinds = { table: "Настольная лампа", pendant: "Подвесной светильник", floor: "Торшер" };
export const money = number => String(number).replace(/\B(?=(\d{3})+(?!\d))/g, " ") + " ₽";
const normalize = text => text.trim().toLowerCase().replaceAll("ё", "е");

export function filterItems(products, { kind, available, sort, query }) {
  const words = normalize(query).split(/\s+/);
  const items = products.filter(p => {
    if (kind !== "all" && p.kind !== kind || available && !p.stock) return false;
    const label = normalize([p.model, p.sku, p.material, p.color, kinds[p.kind]].join(" "));
    return words.every(word => label.includes(word));
  });
  const sortBy = {
    price: (a, b) => a.price_rub - b.price_rub,
    reverse: (a, b) => b.price_rub - a.price_rub,
    stock: (a, b) => b.stock - a.stock,
  };
  return Object.hasOwn(sortBy, sort) ? items.sort(sortBy[sort]) : items;
}

export function preview(text, products) {
  // All three fields in this small update format are codes or integers.
  // Quoting each field is fine. Text fields with commas belong in the Python importer.
  const source = text.replace(/^\uFEFF/, "").trimEnd().split(/\r?\n/);
  const sep = source[0].includes(";") ? ";" : ",";
  const cells = row => row.split(sep).map(value => value.trim().replace(/^"([^"]*)"$/, "$1"));
  const header = cells(source.shift()).map(value => value.toLowerCase());
  if (header.length !== 3 || !["sku", "price_rub", "stock"].every(key => header.includes(key))) {
    throw new Error("Проверьте заголовок. Нужны столбцы sku, price_rub и stock.");
  }
  if (source.length > 5000) throw new Error("Допустимо до 5 000 строк.");
  const bySku = new Map(products.map(p => [p.sku, p]));
  const updates = new Map();
  source.forEach((row, i) => {
    if (!row.trim()) return;
    const fail = reason => { throw new Error("Строка " + (i + 2) + " — " + reason + "."); };
    const fields = cells(row);
    if (fields.length !== header.length) fail("ожидается три значения");
    const sku = fields[header.indexOf("sku")].toUpperCase();
    const old = bySku.get(sku);
    if (!old) fail("артикул не найден");
    if (updates.has(sku)) fail("артикул повторяется");
    const read = (key, min, max) => {
      const field = fields[header.indexOf(key)];
      if (!/^\d{1,8}$/.test(field) || +field < min || +field > max) {
        fail(key === "stock" ? "проверьте остаток" : "проверьте цену в целых рублях");
      }
      return Number(field);
    };
    const price_rub = read("price_rub", 1, 10000000);
    const stock = read("stock", 0, 100000);
    updates.set(sku, { ...old, price_rub, stock });
  });
  if (!updates.size) throw new Error("В прайсе нет строк с данными.");
  return [...updates.values()].filter(p => {
    const old = bySku.get(p.sku);
    return p.price_rub !== old.price_rub || p.stock !== old.stock;
  });
}

export function selection(raw, products) {
  const chosen = new Map();
  const bySku = new Map(products.map(p => [p.sku, p]));
  let adjusted = false;
  for (const pair of raw.split(",")) {
    const [sku, n, ...rest] = pair.split(":");
    const item = bySku.get(sku);
    if (rest.length || !item?.stock || !/^[1-9]\d?$/.test(n) || chosen.has(sku) || chosen.size >= 40) {
      adjusted = true;
      continue;
    }
    const qty = Math.min(Number(n), item.stock);
    if (qty !== Number(n)) adjusted = true;
    chosen.set(sku, qty);
  }
  return { chosen, adjusted };
}

export const encodeList = chosen => [...chosen].map(([sku, qty]) => sku + ":" + qty).join(",");

export function quote(products, chosen) {
  const lines = products.filter(p => chosen.has(p.sku)).map(p => ({
    sku: p.sku, quantity: chosen.get(p.sku), unit_price_rub: p.price_rub,
  }));
  return {
    lines,
    total_rub: lines.reduce((amount, p) => amount + p.quantity * p.unit_price_rub, 0),
  };
}

export function spreadsheet(products, chosen) {
  const rows = [["Артикул", "Модель", "Цвет", "Кол-во", "Цена, руб.", "Сумма, руб."]];
  for (const item of products.filter(p => chosen.has(p.sku))) {
    const qty = chosen.get(item.sku);
    rows.push([item.sku, item.model, item.color, qty, item.price_rub, qty * item.price_rub]);
  }
  const cell = value => '"' + String(value).replaceAll('"', '""') + '"';
  return "\ufeff" + rows.map(row => row.map(cell).join(";")).join("\r\n") + "\r\n";
}
