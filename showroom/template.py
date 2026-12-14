"""Make an editable Excel price sheet from the published collection."""

import argparse
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .catalogue import DEFAULT, read_catalog


def template(catalogue: Path, output: Path) -> None:
    if output.suffix.lower() != ".xlsx":
        raise ValueError("Choose a new .xlsx file.")
    items = read_catalog(catalogue)
    book = Workbook()
    sheet = book.active
    sheet.title = "Прайс"
    sheet.freeze_panes = "B2"
    sheet.append(["sku", "price_rub", "stock"])
    for item in items.values():
        sheet.append([item.sku, item.price_rub, item.stock])
    sheet.auto_filter.ref = sheet.dimensions
    sheet.row_dimensions[1].height = 24
    for cell in sheet[1]:
        cell.font = Font(name="Calibri", bold=True, color="FFFFFF")
        cell.fill = PatternFill(fill_type="solid", fgColor="242820")
        sheet.column_dimensions[cell.column_letter].width = 22
    for column, low, high in (("B", 1, 10_000_000), ("C", 0, 100_000)):
        check = DataValidation(type="whole", operator="between", formula1=str(low), formula2=str(high))
        check.error = f"Укажите целое число от {low} до {high}."
        check.showErrorMessage = True
        sheet.add_data_validation(check)
        check.add(f"{column}2:{column}{len(items) + 1}")
    with output.open("xb") as file:
        book.save(file)
    book.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    try:
        template(DEFAULT, cli.parse_args().output)
    except (OSError, ValueError) as error:
        cli.error(str(error))
