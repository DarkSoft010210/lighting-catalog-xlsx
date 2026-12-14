import json

import pytest
from openpyxl import Workbook

from showroom.catalogue import ROOT, merge, read_catalog
from showroom.template import template


def spreadsheet(path, rows):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    book.save(path)
    book.close()


def test_generated_excel_template_can_be_imported_without_price_changes(catalogue, tmp_path):
    output = tmp_path / "prices.xlsx"
    template(catalogue, output)
    stats = merge(output, catalogue)
    assert stats == {"added": 0, "updated": 0, "unchanged": 9, "total": 9}
    with pytest.raises(FileExistsError):
        template(catalogue, output)


def test_public_collection_and_product_assets_match():
    stats = merge(ROOT / "examples/collection.csv")
    assert stats == {"added": 0, "updated": 0, "unchanged": 9, "total": 9}


def test_preview_is_read_only_and_update_preserves_other_items(catalogue):
    old = read_catalog(catalogue)
    stats = merge(ROOT / "docs/updates.csv", catalogue)
    assert stats == {"added": 0, "updated": 3, "unchanged": 0, "total": 9}
    assert read_catalog(catalogue) == old
    assert merge(ROOT / "docs/updates.csv", catalogue, apply=True) == stats
    new = read_catalog(catalogue)
    assert new["T01"].price_rub == 11800 and new["T01"].stock == 6
    assert new["F06"].stock == 5 and old["F06"].stock == 0
    assert new["F08"] == old["F08"]
    assert merge(ROOT / "docs/updates.csv", catalogue, apply=True)["unchanged"] == 3


def test_excel_and_semicolon_csv_are_equivalent(catalogue, tmp_path):
    sheet = tmp_path / "new.xlsx"
    spreadsheet(sheet, [["sku", "stock", "price_rub"], ["t01", 0, 10001]])
    merge(sheet, catalogue, apply=True)
    source = tmp_path / "export.csv"
    source.write_text("sku;price_rub;stock\nT01;10001;0\n", encoding="utf-8-sig")
    assert merge(source, catalogue)["unchanged"] == 1
    assert read_catalog(catalogue)["T01"].stock == 0


def test_full_import_can_add_an_item(catalogue, tmp_path):
    data = read_catalog(catalogue)["T01"].model_dump()
    data.update(sku="T10", model="Грань")
    book = tmp_path / "models.xlsx"
    spreadsheet(book, [list(data), list(data.values())])
    assert merge(book, catalogue, apply=True)["added"] == 1
    assert read_catalog(catalogue)["T10"].model == "Грань"
    assert len(json.loads(catalogue.read_text(encoding="utf-8"))) == 10


@pytest.mark.parametrize(
    "invalid",
    [
        "T01,1000,1",
        "t01,1000,3",
        "Z94,1000,9",
        "F03,2.1,2",
        "F03,0,1",
        "F03,3,-4",
        "F03,2",
        "F03,1000,2,1",
        "F03,=1000,2",
        "F03,999999999,2",
    ],
)
def test_bad_row_aborts_whole_batch(catalogue, tmp_path, invalid):
    before = catalogue.read_text(encoding="utf-8")
    source = tmp_path / "prices.csv"
    source.write_text(f"sku,price_rub,stock\nT01,1000,1\n{invalid}", encoding="utf-8")
    with pytest.raises(ValueError, match="Row 3"):
        merge(source, catalogue, apply=True)
    assert catalogue.read_text(encoding="utf-8") == before


def test_formula_and_unknown_image_are_rejected(catalogue, tmp_path):
    sheet = tmp_path / "prices.xlsx"
    spreadsheet(sheet, [["sku", "price_rub", "stock"], ["T01", "=4+3", 2]])
    with pytest.raises(ValueError, match="price_rub"):
        merge(sheet, catalogue, apply=True)
    item = read_catalog(catalogue)["T01"].model_dump()
    item["image"] = "missing.webp"
    spreadsheet(sheet, [list(item), list(item.values())])
    with pytest.raises(ValueError, match="image"):
        merge(sheet, catalogue, apply=True)


def test_wrong_headers_and_empty_book_do_not_replace_catalogue(catalogue, tmp_path):
    sheet = tmp_path / "prices.csv"
    for text in ("", "sku,sku,stock\nT01,1,1", "sku,stock,price_rub\n"):
        sheet.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            merge(sheet, catalogue, apply=True)
    assert len(read_catalog(catalogue)) == 9
