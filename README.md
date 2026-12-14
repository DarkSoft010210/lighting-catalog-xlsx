# Полутон — каталог света из Excel

**[Открыть каталог](https://darksoft010210.github.io/lighting-catalog-xlsx/)** · [Готовая подборка на 43 700 ₽](https://darksoft010210.github.io/lighting-catalog-xlsx/?list=T01:2,P02:1) · [Скачать прайс Excel](https://darksoft010210.github.io/lighting-catalog-xlsx/prices.xlsx) · [English](#english)

Дизайнеру нужно согласовать свет для квартиры. Он собирает комплект из нескольких моделей и делится ссылкой. Менеджер открывает ту же подборку, проверяет остатки и выгружает расчёт. Когда меняется прайс, ранее принятые заявки сохраняют согласованные цены.

[![Каталог из девяти светильников с выбором по типу, наличию и цене](docs/catalog-preview.png)](https://darksoft010210.github.io/lighting-catalog-xlsx/)

## Быстрая проверка

[Откройте готовую подборку](https://darksoft010210.github.io/lighting-catalog-xlsx/?list=T01:2,P02:1). В ней две настольные лампы «Складка» и один подвес «Орбита». Скачайте CSV и закройте подборку.

В разделе «Прайс» нажмите «Проверить пример». У трёх моделей изменятся цены или остатки. Примените обновление и откройте подборку ещё раз. Общая сумма снизится с 43 700 ₽ до 42 500 ₽. Торшер «Чаша» появится в наличии. Исходные данные можно восстановить одной кнопкой.

| Сценарий | Что проверить |
|---|---|
| Ссылка на [карточку T01](https://darksoft010210.github.io/lighting-catalog-xlsx/?model=T01) | Цвет, материал, габариты, наличие и добавление в подборку |
| Ссылка на [комплект](https://darksoft010210.github.io/lighting-catalog-xlsx/?list=T01:2,P02:1) | В адресе только артикулы и количество. Цены подставляются из текущего каталога |
| Загрузка [CSV](docs/updates.csv) | Предпросмотр изменений. Неверный артикул или дубль останавливает всю загрузку |
| Заявка | Состав, количество и цены в JSON. В локальной версии сервер проверяет стоимость и записывает заявку в SQLite |

**В браузере** это самостоятельная демонстрация с вымышленными товарами. Никаких продаж, оплаты и передачи данных. Пробный CSV или Excel обрабатывается в текущей вкладке. Для примера заявки используется тестовый адрес.

Чтобы проверить свой прайс, скачайте [шаблон Excel](docs/prices.xlsx). Измените цену в B2 и сохраните файл. Нажмите «Прайс», выберите XLSX и проверьте [разницу до применения](docs/price-preview.png). Пустая цена, повтор артикула или формула остановят обновление.

**Локально** работают импорт из Excel, FastAPI и хранилище заявок. При применении пробного прайса в интерфейсе форма временно переключается в режим демонстрации. Для постоянного обновления используйте импорт ниже.

## Запуск локальной версии

В корне репозитория в отдельном окружении Python 3.11+ выполните команды ниже.

```bash
python -m pip install -r requirements-dev.txt
python -m uvicorn showroom.api:app --host 127.0.0.1 --port 8000
```

Перейдите на [локальную главную](http://127.0.0.1:8000/) и откройте подборку. Введите тестовый адрес `buyer@example.test` и нажмите «Сохранить заявку». Повторная отправка с тем же идентификатором и составом возвращает исходный номер. При расхождении цены или остатка сервер попросит пересмотреть расчёт. Запрос коммерческого предложения не резервирует товар.

После первой заявки выгрузите таблицу менеджера. Для каждой позиции сохраняются данные на момент обращения. Идентификаторы и контакты находятся в локальной базе `data/requests.db`. Публичной выдачи списка заявок нет.

```bash
python -m showroom.export data/requests.xlsx
```

## Изменить цены и остатки

Первые две команды создают редактируемый Excel и проверяют его без записи. Перед второй командой измените цену или остаток в таблице и сохраните файл. Для обновления каталога выполните третью команду.

```bash
python -m showroom.template my-prices.xlsx
python -m showroom.catalogue my-prices.xlsx
python -m showroom.catalogue my-prices.xlsx --apply
```

Поддерживаются один лист XLSX или CSV в UTF-8. Для CSV допустимы запятая и точка с запятой. В столбцах `price_rub` и `stock` нужны целые числа. Формулы не вычисляются. Допускается до 5 000 строк и файл до 5 МБ. В браузере действуют ограничения до 1 МБ и трёх столбцов обновления. Встроенный [модуль чтения XLSX](docs/workbook.mjs) рассчитан на обычный шаблон с одним листом. Если браузер не поддерживает распаковку, используйте CSV.

[Полная таблица](examples/collection.csv) позволяет добавить модель с уникальным артикулом и изображением из `docs/images/`. Укажите тип `table`, `pendant` или `floor`. Если модель отсутствует в новом файле, она останется в каталоге. Укажите нулевой остаток, чтобы убрать товар из доступных. Импорт сначала проверяет все строки и только затем заменяет `docs/catalog.json`. Не запускайте несколько импортов одновременно.

## Тесты и устройство проекта

```bash
python -m pytest -q
node --test tests/catalogue.test.mjs tests/workbook.test.mjs
```

Для тестов интерфейсной логики нужен Node.js 22+ без npm-пакетов. [Проверки импорта](tests/test_import.py) охватывают Excel, повреждённые строки, повторные артикулы и сохранность старых данных. [Проверки API](tests/test_quotes.py) включают пять одновременных запросов с одним номером и повтор после смены цены.

- [Модуль импорта](showroom/catalogue.py) и [пример прайса](docs/updates.csv)
- [Форма и клиентская логика](docs/shop.mjs) и [расчёт комплекта](docs/catalogue.mjs)
- [API заявок](showroom/api.py) и [выгрузка Excel](showroom/export.py)
- [Результат на телефоне](docs/selection-preview.png)

Для отдельной [браузерной проверки](checks/browser.py) установите Playwright в тестовую среду. Команда запускает временный сервер на локальном компьютере, скачивает шаблон, меняет два значения и сверяет новую сумму на экранах 390 и 1280 px.

```bash
python -m pip install playwright
python -m playwright install chromium
python checks/browser.py
```

Для установленного браузера на базе Chromium можно указать путь в переменной `BROWSER_EXECUTABLE` и пропустить установку Chromium.

## Предметные иллюстрации

Все девять светильников построены из геометрических профилей в [сцене Blender](studio/render.py). Готовые WebP уже входят в проект. Для повторного рендера одной модели используйте отдельное окружение Python 3.13 с `bpy==5.3.1` и команду `python studio/render.py --models T01 --out renders`. Шрифт [Onest](https://github.com/google/fonts/tree/main/ofl/onest) хранится локально с [лицензией OFL](docs/fonts/OFL.txt).

## English

[Open a saved lighting selection](https://darksoft010210.github.io/lighting-catalog-xlsx/?list=T01:2,P02:1). This original portfolio project turns a spreadsheet into a searchable catalogue. Pick products, share a link containing only SKUs and quantities, preview a supplier update and export a quote. Nine original Blender models are included.

The public site processes sample data locally. The Python version imports CSV and XLSX, rechecks prices and availability, and stores each quote once in SQLite. An Excel export preserves the original quoted prices. It is a request workflow without payment or inventory reservation.
