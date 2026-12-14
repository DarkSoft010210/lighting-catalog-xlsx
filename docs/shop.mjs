import { encodeList, filterItems, kinds, money, preview, quote, selection, spreadsheet } from "./catalogue.mjs";

const el = id => document.getElementById(id);
const local = document.body.dataset.mode === "api";
let original = [];
let products = [];
let chosen = new Map();
let kind = "all";
let pending = [];
let revision = 0;
let requestKey;
let noticeTimer;
let saved = null;
let sending = false;
let sendingVersion = 0;

const product = sku => products.find(p => p.sku === sku);
const simulated = () => !local || products !== original;

function node(tag, label, cls) {
  const part = document.createElement(tag);
  if (label !== null) part.textContent = label;
  if (cls) part.className = cls;
  return part;
}

function icon(id) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "#" + id);
  svg.append(use);
  return svg;
}

function action(use, label, handler) {
  const button = node("button", null, "icon");
  button.type = "button";
  button.setAttribute("aria-label", label);
  button.title = label;
  button.append(icon(use));
  button.addEventListener("click", handler);
  return button;
}

function notify(text) {
  clearTimeout(noticeTimer);
  el("notice").textContent = text;
  noticeTimer = setTimeout(() => { el("notice").textContent = ""; }, 3200);
}

function show(id) {
  const dialog = el(id);
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}

function urlFor(key, value) {
  const url = new URL(location.pathname, location.origin);
  url.searchParams.set(key, value);
  return url.href;
}

async function share(url, feedback) {
  try {
    await navigator.clipboard.writeText(url);
    feedback.textContent = "Ссылка скопирована.";
  } catch {
    feedback.textContent = url;
  }
}

function download(filename, contents, type) {
  const link = node("a", "");
  link.href = URL.createObjectURL(new Blob([contents], { type }));
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1500);
}

function resetRequest() {
  sendingVersion += 1;
  requestKey = null;
  saved = null;
  el("result").textContent = "";
  el("result").className = "";
  el("payload").hidden = true;
}

function countSelection() {
  el("counter").textContent = [...chosen.values()].reduce((a, b) => a + b, 0);
}

function mark(button, item) {
  const active = chosen.has(item.sku);
  const title = (active ? "Убрать из подборки — " : "В подборку — ") + item.model;
  button.setAttribute("aria-label", title);
  button.setAttribute("aria-pressed", String(active));
  button.title = title;
  button.replaceChildren(icon(active ? "check" : "plus"));
}

function change(item, qty) {
  if (qty > 0 && !chosen.has(item.sku) && chosen.size >= 40) {
    notify("В подборке может быть до 40 моделей.");
    return false;
  }
  if (qty > 0) chosen.set(item.sku, Math.min(item.stock, 99, qty));
  else chosen.delete(item.sku);
  resetRequest();
  countSelection();
  const button = el("pick-" + item.sku);
  if (button) mark(button, item);
  return true;
}

function render() {
  const list = filterItems(products, {
    available: el("available").checked, query: el("query").value, kind, sort: el("sort").value,
  });
  el("gallery").replaceChildren();
  el("count").textContent = list.length;
  el("empty").hidden = list.length !== 0;
  for (const [index, item] of list.entries()) {
    const card = node("article", null, "tile");
    const link = node("a", null, "tile-link");
    link.href = urlFor("model", item.sku);
    link.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
      event.preventDefault();
      detail(item);
    });
    const fig = node("figure", null, "picture");
    const image = new Image(960, 1056);
    image.alt = item.model + ", " + item.color.toLowerCase();
    image.loading = index < 3 ? "eager" : "lazy";
    image.src = "images/" + item.image;
    fig.append(image);
    const meta = node("div", null, "tile-meta");
    const heading = node("div", null, "product-title");
    heading.append(node("h3", item.model), node("strong", money(item.price_rub)));
    const description = node("p", kinds[item.kind]);
    description.append(node("span", " · " + item.color, "finish"));
    meta.append(heading, description);
    link.append(fig, meta);
    card.append(link);
    if (item.stock) {
      const button = action("plus", "", () => {
        if (change(item, chosen.has(item.sku) ? 0 : 1)) {
          notify(chosen.has(item.sku) ? "В подборке — «" + item.model + "»" : "Из подборки убрана модель «" + item.model + "»");
        }
      });
      button.id = "pick-" + item.sku;
      mark(button, item);
      card.append(button);
    } else {
      fig.append(node("span", "Нет в наличии", "sold"));
    }
    el("gallery").append(card);
  }
  el("override").hidden = products === original;
  countSelection();
}

function detail(item) {
  el("model").textContent = item.model;
  el("photo").src = "images/" + item.image;
  el("photo").alt = item.model + " — " + item.color;
  el("type").textContent = kinds[item.kind] + " · " + item.sku;
  el("price").textContent = money(item.price_rub);
  el("spec").replaceChildren();
  for (const [label, value] of [
    ["Цвет", item.color], ["Материал", item.material],
    ["Ширина", item.width_mm + " мм"], ["Высота", item.height_mm + " мм"],
  ]) {
    const row = node("div", null, "variant");
    row.append(node("dt", label), node("dd", value));
    el("spec").append(row);
  }
  el("inventory").textContent = item.stock ? "В наличии " + item.stock + " шт." : "Сейчас нет в наличии";
  el("model-feedback").textContent = "";
  el("include").disabled = !item.stock;
  el("include").textContent = !item.stock ? "Нет в наличии" : chosen.has(item.sku) ? "Открыть подборку" : "Добавить в подборку";
  el("include").onclick = () => {
    if (!chosen.has(item.sku) && !change(item, 1)) {
      el("model-feedback").textContent = "В подборке уже 40 моделей.";
      return;
    }
    el("detail").close();
    openList();
  };
  el("share-product").onclick = () => share(urlFor("model", item.sku), el("model-feedback"));
  show("detail");
}

function updateList(hint = "") {
  const data = quote(products, chosen);
  const target = el("lines");
  target.replaceChildren();
  el("list-hint").textContent = hint || (chosen.size
    ? "Количество ограничено доступным остатком. Вы можете скачать расчёт или поделиться подборкой."
    : "Пока нет моделей. Нажмите плюс на фотографии светильника, чтобы добавить его сюда.");
  for (const [sku, n] of chosen) {
    const item = product(sku);
    const row = node("article", null);
    const thumb = new Image(120, 132);
    thumb.src = "images/" + item.image;
    thumb.alt = "";
    const info = node("div", null);
    info.append(node("h3", item.model), node("p", item.sku + " · " + money(item.price_rub) + " за шт."));
    const controls = node("div", null, "line-actions");
    const group = node("div", null, "quantity");
    const adjust = delta => {
      change(item, n + delta);
      updateList();
      const same = el((delta === 1 ? "plus-" : "minus-") + sku);
      (same && !same.disabled ? same : el("minus-" + sku) || el("back")).focus({ preventScroll: true });
    };
    const dec = action(n === 1 ? "cross" : "minus", (n === 1 ? "Убрать " : "Меньше ") + item.model, () => adjust(-1));
    const inc = action("plus", "Больше " + item.model, () => adjust(1));
    dec.id = "minus-" + sku;
    inc.id = "plus-" + sku;
    inc.disabled = n >= Math.min(99, item.stock);
    group.append(dec, node("span", n), inc);
    controls.append(group, node("strong", money(n * item.price_rub)));
    info.append(controls);
    row.append(thumb, info);
    target.append(row);
  }
  el("list-actions").hidden = !chosen.size;
  el("sum").textContent = money(data.total_rub);
  el("contact-field").hidden = simulated();
  el("request").elements.contact.disabled = simulated();
  el("request").elements.contact.required = !simulated();
  el("submit").textContent = simulated() ? "Сформировать заявку" : "Сохранить заявку";
  el("request-note").textContent = simulated()
    ? "Тестовая заявка останется в этой вкладке. Её можно скачать в формате JSON."
    : "Заявка будет записана в локальную базу. Резерв и оплата не предусмотрены.";
}

function openList(hint = "") {
  updateList(hint);
  show("basket");
}

async function submit(event) {
  event.preventDefault();
  if (sending || !chosen.size) return;
  const version = sendingVersion;
  const { lines, total_rub } = quote(products, chosen);
  const contact = simulated() ? "designer@example.test" : el("request").elements.contact.value.trim();
  requestKey ??= crypto.randomUUID();
  const body = { request_id: requestKey, contact, lines };
  const demo = simulated();
  sending = true;
  el("submit").disabled = true;
  el("result").className = "";
  try {
    if (demo) {
      el("result").textContent = "Подготовлена демо-заявка на " + money(total_rub) + ". Данные никуда не отправлены.";
    } else {
      const response = await fetch("api/requests", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
        signal: AbortSignal.timeout(10000),
      });
      if (version !== sendingVersion) return;
      if (response.status === 409) throw new Error("Цены или остатки изменились. Обновите каталог и проверьте подборку.");
      if (response.status === 422) throw new Error("Проверьте электронную почту и количество светильников.");
      if (!response.ok) throw new Error("Не получили подтверждение. Повторите отправку с тем же номером.");
      const result = await response.json();
      if (version !== sendingVersion) return;
      el("result").textContent = "Заявка №" + result.number + (result.replayed ? " уже сохранена. " : " сохранена. ") + "Сумма — " + money(result.total_rub) + ".";
    }
    saved = body;
    el("payload").hidden = false;
  } catch (error) {
    if (version !== sendingVersion) return;
    el("result").className = "error";
    el("result").textContent = error.constructor === Error ? error.message : "Нет подтверждения от сервера. Попробуйте ещё раз.";
  } finally {
    sending = false;
    el("submit").disabled = false;
    el("result").scrollIntoView({ block: "nearest" });
  }
}

function reprice(next) {
  products = next;
  const before = encodeList(chosen);
  if (before) chosen = selection(before, products).chosen;
  resetRequest();
  render();
  notify(before !== encodeList(chosen) ? "Цены обновлены. Количество в подборке изменено по остаткам." : "Прайс обновлён.");
}

async function inspect(read) {
  const token = ++revision;
  const output = el("diff");
  output.className = "";
  output.textContent = "Проверяем строки…";
  el("apply").hidden = true;
  try {
    const text = await read();
    if (token !== revision) return;
    pending = preview(text, products);
    output.textContent = pending.length ? "Моделей с изменениями — " + pending.length : "Цены и остатки уже совпадают.";
    for (const item of pending) {
      const old = product(item.sku);
      const entry = node("article", null);
      entry.append(node("strong", old.model + " · " + old.sku));
      if (item.price_rub !== old.price_rub) entry.append(node("p", money(old.price_rub) + " → " + money(item.price_rub)));
      if (item.stock !== old.stock) entry.append(node("p", "Остаток " + old.stock + " → " + item.stock + " шт."));
      output.append(entry);
    }
    el("apply").hidden = pending.length === 0;
  } catch (error) {
    if (token !== revision) return;
    pending = [];
    output.className = "error";
    output.textContent = error.constructor === Error ? error.message : "Не удалось прочитать прайс. Проверьте файл.";
  }
}

function selectKind(key) {
  kind = key;
  for (const button of el("kinds").children) button.setAttribute("aria-pressed", String(button.dataset.kind === kind));
  render();
}

for (const button of document.querySelectorAll("[data-dismiss]")) {
  button.onclick = () => button.closest("dialog").close();
}
for (const dialog of document.querySelectorAll("dialog")) {
  dialog.onclick = event => {
    const r = dialog.getBoundingClientRect();
    if (event.target === dialog && (event.clientX < r.left || event.clientX > r.right
      || event.clientY < r.top || event.clientY > r.bottom)) dialog.close();
  };
}
for (const button of el("kinds").children) button.onclick = () => selectKind(button.dataset.kind);
el("query").oninput = el("sort").onchange = el("available").onchange = render;
el("clear").onclick = () => {
  el("query").value = "";
  el("sort").value = "curated";
  el("available").checked = false;
  selectKind("all");
  el("query").focus();
};
el("selection").onclick = () => openList();
el("share").onclick = () => {
  el("result").className = "";
  share(urlFor("list", encodeList(chosen)), el("result"));
  el("list-hint").textContent = "Ссылка содержит только модели и количество. У получателя откроется основной прайс.";
};
el("download").onclick = () => download("poluton.csv", spreadsheet(products, chosen), "text/csv;charset=utf-8");
el("request").onsubmit = submit;
el("request").elements.contact.oninput = resetRequest;
el("payload").onclick = () => {
  if (saved) download("poluton-request.json", JSON.stringify(saved, null, 2), "application/json");
};
el("prices").onclick = () => {
  revision++;
  el("apply").hidden = true;
  el("diff").textContent = "";
  el("diff").className = "";
  el("file-input").value = "";
  show("price-list");
};
el("sample").onclick = () => {
  el("file-input").value = "";
  inspect(async () => {
    const response = await fetch("updates.csv");
    if (!response.ok) throw new Error("Прайс недоступен. Повторите попытку позже.");
    return response.text();
  });
};
el("file-input").onchange = event => {
  const file = event.target.files[0];
  if (!file) return;
  inspect(async () => {
    if (file.size > 1000000) throw new Error("Выберите файл до 1 МБ.");
    if (/\.xlsx$/i.test(file.name)) {
      const { priceTable } = await import("./workbook.mjs");
      return priceTable(await file.arrayBuffer());
    }
    if (!/\.csv$/i.test(file.name)) throw new Error("Выберите прайс Excel (.xlsx) или CSV.");
    return new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
  });
};
el("apply").onclick = () => {
  const updates = new Map(pending.map(item => [item.sku, item]));
  reprice(products.map(p => updates.get(p.sku) ?? p));
  el("price-list").close();
};
el("restore").onclick = () => reprice(original);

async function start() {
  const response = await fetch("catalog.json", { cache: "no-cache" });
  if (!response.ok) throw new Error("Could not load catalogue");
  original = await response.json();
  products = original;
  if (local) el("disclosure").textContent = "Локальный режим. Заявки сохраняются в SQLite. При пробном прайсе доступен только предпросмотр.";
  el("loading").hidden = true;
  el("prices").disabled = el("selection").disabled = false;
  const params = new URLSearchParams(location.search);
  const desired = params.get("list");
  const model = params.get("model");
  const fromLink = desired ? selection(desired, products) : null;
  if (fromLink) chosen = fromLink.chosen;
  render();
  if (fromLink) openList(fromLink.adjusted ? "Некоторые позиции недоступны. Подборка скорректирована по текущим остаткам." : "");
  else if (model && product(model)) detail(product(model));
  else if (model) notify("Модель не найдена. Показываем всю коллекцию.");
}

start().catch(() => {
  el("loading").hidden = false;
  el("loading").textContent = "Не удалось загрузить каталог. Обновите страницу или запустите локальный сервер по инструкции в README.";
});
