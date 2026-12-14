"""Local quote-request API. GitHub Pages runs a separate, browser-only preview."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .catalogue import DEFAULT, ROOT, read_catalog

DATABASE = ROOT / "data" / "requests.db"


class Line(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(pattern=r"^[A-Z][A-Z0-9-]{1,23}$")
    quantity: int = Field(strict=True, gt=0, le=99)
    unit_price_rub: int = Field(strict=True, gt=0, le=10_000_000)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_id: UUID
    contact: str = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=180)
    lines: list[Line] = Field(min_length=1, max_length=40)

    @field_validator("lines")
    @classmethod
    def unique_skus(cls, lines: list[Line]) -> list[Line]:
        if len({item.sku for item in lines}) != len(lines):
            raise ValueError("Combine repeated product codes into one line.")
        return sorted(lines, key=lambda item: item.sku)


def save_request(request: Request, database: Path, catalogue: Path) -> dict:
    key = str(request.request_id)
    digest = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database, timeout=5)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS quotes (
            id INTEGER PRIMARY KEY,
            request_id TEXT UNIQUE NOT NULL, digest TEXT NOT NULL,
            contact TEXT NOT NULL, lines TEXT NOT NULL, total_rub INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT id, digest, total_rub FROM quotes WHERE request_id = ?", (key,)).fetchone()
        if existing:
            number, original, total = existing
            if original != digest:
                raise HTTPException(409, "This request ID belongs to another selection.")
            return {"number": number, "total_rub": total, "replayed": True}
        current = read_catalog(catalogue)
        total = 0
        lines = []
        for line in request.lines:
            product = current.get(line.sku)
            if not product or line.quantity > product.stock or line.unit_price_rub != product.price_rub:
                raise HTTPException(409, "Price or availability changed. Refresh the catalogue.")
            total += product.price_rub * line.quantity
            lines.append({**line.model_dump(), "model": product.model, "color": product.color})
        result = db.execute(
            "INSERT INTO quotes (request_id, digest, contact, lines, total_rub) VALUES (?,?,?,?,?)",
            (key, digest, request.contact, json.dumps(lines, ensure_ascii=False), total),
        )
        return {"number": result.lastrowid, "total_rub": total, "replayed": False}


def make_app(database: Path = DATABASE, catalogue: Path = DEFAULT) -> FastAPI:
    app = FastAPI(title="Poluton · quote requests")
    web = ROOT / "docs"

    @app.get("/", response_class=HTMLResponse)
    def home():
        page = (web / "index.html").read_text(encoding="utf-8")
        return page.replace('data-mode="preview"', 'data-mode="api"', 1)

    @app.get("/catalog.json")
    def products():
        return list(read_catalog(catalogue).values())

    @app.post("/api/requests")
    def submit(request: Request):
        return save_request(request, database, catalogue)

    app.mount("/", StaticFiles(directory=web), name="assets")
    return app


app = make_app()
