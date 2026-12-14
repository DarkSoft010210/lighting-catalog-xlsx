from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from showroom.api import Request, make_app, save_request
from showroom.catalogue import ROOT, merge
from showroom.export import export


def request():
    return {
        "request_id": str(uuid4()),
        "contact": "sample@example.test",
        "lines": [
            {"sku": "T01", "quantity": 2, "unit_price_rub": 12400},
            {"sku": "P02", "quantity": 1, "unit_price_rub": 18900},
        ],
    }


def test_one_snapshot_per_request_even_after_prices_change(catalogue, tmp_path):
    database = tmp_path / "inbox.db"
    with TestClient(make_app(database, catalogue)) as client:
        assert 'data-mode="api"' in client.get("/").text
        assert client.get("/shop.mjs").status_code == 200
        assert "javascript" in client.get("/catalogue.mjs").headers["content-type"]
        data = request()
        response = client.post("/api/requests", json=data)
        assert response.json() == {"number": 1, "total_rub": 43700, "replayed": False}
        assert data["contact"] not in response.text
        merge(ROOT / "docs/updates.csv", catalogue, apply=True)
        data["lines"].reverse()
        retry = client.post("/api/requests", json=data)
        assert retry.json() == {"number": 1, "total_rub": 43700, "replayed": True}
        assert client.post("/api/requests", json=request()).status_code == 409
        assert client.post("/api/requests", json=data | {"contact": "changed@example.test"}).status_code == 409
        assert client.get("/api/requests").status_code in {404, 405}
        assert len(client.get("/catalog.json").json()) == 9
    output = tmp_path / "inbox.xlsx"
    assert export(database, output) == 1
    with pytest.raises(FileExistsError):
        export(database, output)
    book = load_workbook(output, read_only=True)
    try:
        labels, pendant, table = list(book.active.values)
        assert labels[2] == "Электронная почта"
        assert pendant[3] == "P02" and pendant[7] == 18900
        assert table[7] == 12400 and table[8] == 24800
    finally:
        book.close()


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"sku": "F06"}, 409),
        ({"sku": "XX00"}, 409),
        ({"quantity": 9}, 409),
        ({"quantity": True}, 422),
        ({"unit_price_rub": 99}, 409),
        ({"quantity": 0}, 422),
        ({"quantity": 1.1}, 422),
    ],
)
def test_recheck_price_stock_and_quantity(catalogue, tmp_path, changes, code):
    with TestClient(make_app(tmp_path / "quotes.db", catalogue)) as client:
        data = request()
        data["lines"][0].update(changes)
        assert client.post("/api/requests", json=data).status_code == code
        assert client.post("/api/requests", json=request()).json()["number"] == 1


def test_reject_duplicate_lines_and_invalid_contact(catalogue, tmp_path):
    with TestClient(make_app(tmp_path / "quotes.db", catalogue)) as client:
        data = request()
        assert client.post("/api/requests", json=data | {"contact": " "}).status_code == 422
        data["lines"] *= 2
        assert client.post("/api/requests", json=data).status_code == 422


def test_simultaneous_requests_produce_one_row(catalogue, tmp_path):
    payload = Request.model_validate(request())
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda _: save_request(payload, tmp_path / "q.db", catalogue), range(5)))
    assert {result["number"] for result in results} == {1}
    assert sum(result["replayed"] for result in results) == 4
