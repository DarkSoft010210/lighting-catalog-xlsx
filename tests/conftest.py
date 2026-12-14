from pathlib import Path

import pytest

from showroom.catalogue import ROOT, merge


@pytest.fixture
def catalogue(tmp_path: Path) -> Path:
    target = tmp_path / "catalog.json"
    pictures = tmp_path / "images"
    pictures.mkdir()
    for line in (ROOT / "examples/collection.csv").read_text(encoding="utf-8").splitlines()[1:]:
        (pictures / line.split(",")[-1]).touch()
    merge(ROOT / "examples/collection.csv", target, apply=True)
    return target
