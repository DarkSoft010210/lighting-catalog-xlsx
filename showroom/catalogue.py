"""Validate a complete collection or a price update before changing the website."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections.abc import Iterator
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "docs" / "catalog.json"
LIMIT = 5000
PATCH = {"sku", "price_rub", "stock"}


class Product(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)

    sku: str = Field(pattern=r"^[A-Z][A-Z0-9-]{1,23}$")
    model: str = Field(min_length=1, max_length=60)
    kind: Literal["table", "floor", "pendant"]
    color: str = Field(min_length=1, max_length=50)
    material: str = Field(min_length=1, max_length=120)
    width_mm: int = Field(strict=True, gt=0, le=5000)
    height_mm: int = Field(strict=True, gt=0, le=5000)
    price_rub: int = Field(strict=True, gt=0, le=10_000_000)
    stock: int = Field(strict=True, ge=0, le=100_000)
    image: str = Field(pattern=r"^[A-Za-z0-9_-]{1,48}\.(webp|jpg|png)$")

    @field_validator("model", "color", "material")
    @classmethod
    def plain_text(cls, value: str) -> str:
        if value[0] in "=+-@" or not value.isprintable():
            raise ValueError("use a plain label")
        return value


def source_rows(path: Path) -> Iterator[tuple]:
    if path.stat().st_size > 5_000_000:
        raise ValueError("File exceeds 5 MB.")
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        from openpyxl.utils.exceptions import InvalidFileException

        try:
            book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
        except (InvalidFileException, BadZipFile, ParseError, KeyError) as exc:
            raise ValueError("Invalid XLSX workbook.") from exc
        try:
            if len(book.worksheets) != 1:
                raise ValueError("Use a single worksheet.")
            sheet = book.worksheets[0]
            if sheet.max_column and sheet.max_column > len(Product.model_fields):
                raise ValueError("Unexpected columns. Remove unused formatted cells.")
            yield from sheet.iter_rows(values_only=True)
        finally:
            book.close()
    elif path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            first = stream.readline()
            stream.seek(0)
            reader = csv.reader(stream, delimiter=";" if ";" in first else ",", strict=True)
            for row in reader:
                yield tuple(row)
    else:
        raise ValueError("Use .csv or .xlsx.")


def read_catalog(path: Path) -> dict[str, Product]:
    items = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(items, list) or not 1 <= len(items) <= LIMIT:
        raise ValueError("Expected a non-empty catalogue.")
    products = [Product.model_validate(data) for data in items]
    records = {p.sku: p for p in products}
    if len(records) != len(products):
        raise ValueError("Duplicate SKU in current catalogue.")
    return records


def parse_row(data: dict, current: dict[str, Product], patch: bool) -> Product:
    sku = str(data["sku"]).strip().upper()
    if patch:
        if sku not in current:
            raise ValueError("unknown SKU for a stock update")
        data = current[sku].model_dump() | data
    data["sku"] = sku
    for key in ("width_mm", "height_mm", "price_rub", "stock"):
        raw = str(data[key]).strip()
        if not re.fullmatch(r"[0-9]{1,8}", raw):
            raise ValueError(f"{key} must be a whole number")
        data[key] = int(raw)
    try:
        return Product.model_validate(data)
    except ValidationError as exc:
        error = exc.errors()[0]
        raise ValueError(f"{error['loc'][0]}: {error['msg']}") from exc


def merge(source: Path, target: Path = DEFAULT, *, apply: bool = False) -> dict:
    """Upsert only supplied SKUs. A bad row prevents the entire update."""
    current = read_catalog(target) if target.exists() else {}
    result = current.copy()
    rows = source_rows(source)
    seen = set()
    try:
        headers = [str(h).strip().lower() for h in next(rows, ())]
        patch = set(headers) == PATCH
        if len(set(headers)) != len(headers) or (not patch and set(headers) != set(Product.model_fields)):
            raise ValueError("Header must match collection.csv or updates.csv.")
        for number, row in enumerate(rows, start=2):
            if number > LIMIT + 1:
                raise ValueError(f"Limit is {LIMIT} data rows.")
            if all(value is None or value == "" for value in row):
                continue
            try:
                if len(row) != len(headers):
                    raise ValueError("incorrect number of columns")
                product = parse_row(dict(zip(headers, row, strict=True)), current, patch)
                if product.sku in seen:
                    raise ValueError("duplicate SKU")
                if not (target.parent / "images" / product.image).is_file():
                    raise ValueError("missing local product image")
            except ValueError as exc:
                raise ValueError(f"Row {number}: {exc}") from exc
            seen.add(product.sku)
            result[product.sku] = product
    finally:
        rows.close()
    if not seen or len(result) > LIMIT:
        raise ValueError(f"Upload at least one row. The catalogue limit is {LIMIT} items.")
    added = len(seen - current.keys())
    changed = sum(current[k] != result[k] for k in seen & current.keys())
    report = {"added": added, "updated": changed, "unchanged": len(seen) - added - changed, "total": len(result)}
    if apply and (added or changed):
        data = [item.model_dump() for item in result.values()]
        payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        with NamedTemporaryFile("w", dir=target.parent, delete=False, encoding="utf-8", newline="\n") as f:
            temporary = Path(f.name)
            try:
                f.write(payload)
            except OSError:
                f.close()
                temporary.unlink(missing_ok=True)
                raise
        try:
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("--target", type=Path, default=DEFAULT)
    cli.add_argument("--apply", action="store_true", help="Write the validated catalogue atomically.")
    args = cli.parse_args()
    try:
        stats = merge(args.source, args.target, apply=args.apply)
    except (OSError, ValueError, csv.Error, ParseError) as error:
        cli.error(str(error))
    print("Applied" if args.apply else "Preview only", json.dumps(stats))
