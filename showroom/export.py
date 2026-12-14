"""Write a manager's local spreadsheet from the stored quote snapshots."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from openpyxl import Workbook

from .api import DATABASE


def export(database: Path, output: Path) -> int:
    if output.suffix.lower() != ".xlsx":
        raise ValueError("Choose a new file with the .xlsx extension.")
    book = Workbook()
    sheet = book.active
    sheet.title = "Заявки"
    sheet.freeze_panes = "B2"
    sheet.append(
        ["Заявка", "Дата UTC", "Электронная почта", "Артикул", "Модель", "Цвет", "Кол-во", "Цена, ₽", "Сумма, ₽"]
    )
    count = 0
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for code, date, contact, raw in db.execute(
            "SELECT id, created_at, contact, lines FROM quotes ORDER BY id DESC"
        ):
            count += 1
            for line in json.loads(raw):
                qty, price = line["quantity"], line["unit_price_rub"]
                sheet.append([code, date, contact, line["sku"], line["model"], line["color"], qty, price, price * qty])
                # Keep even an unusual email address as text in the spreadsheet.
                sheet.cell(sheet.max_row, 3).data_type = "s"
    sheet.auto_filter.ref = sheet.dimensions
    for letter, width in zip("ABCDEFGHI", (10, 22, 32, 13, 19, 16, 11, 14, 14), strict=True):
        sheet.column_dimensions[letter].width = width
    with output.open("xb") as file:
        book.save(file)
    book.close()
    return count


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    try:
        count = export(DATABASE, cli.parse_args().output)
    except (OSError, sqlite3.Error, ValueError) as error:
        cli.error(str(error))
    print("Exported requests:", count)
