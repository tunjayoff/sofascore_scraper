"""
Karakterizasyon: tests/fixtures/status altındaki her gerçek yanıt için extract_scores kararları.

Beklenen değerler tests/fixtures/status_golden.json'da durur; spor kayıt defterine (sofascore_scraper/sports.py) geçmeden
önceki kodla üretildi. Yeni spor eklemek ya da kayıt defterini değiştirmek mevcut sporların çıktısını
değiştirmemeli. Davranış bilerek değiştirildiyse dosya şöyle yeniden üretilir:

    REGEN_STATUS_GOLDEN=1 python -m pytest tests/test_status_golden.py

Fixture başına kayıt:
  - scores: extract_scores sonucu (sınıf adı + alanlar)
"""
import dataclasses
import json
import os
from pathlib import Path

import pytest

from sofascore_scraper.sports import sport_slugs
from sofascore_scraper.status import extract_scores

FIXTURES = Path(__file__).parent / "fixtures" / "status"
GOLDEN = Path(__file__).parent / "fixtures" / "status_golden.json"
PATHS = sorted(FIXTURES.glob("*/*.json"))


def _key(path: Path) -> str:
    return f"{path.parent.name}/{path.stem}"


def _snapshot(path: Path) -> dict:
    sport = path.parent.name
    event = json.loads(path.read_text(encoding="utf-8"))
    event["id"] = event["event_id"]
    sheet = extract_scores(event, sport)
    scores = dataclasses.asdict(sheet)
    scores["status_class"] = sheet.status_class.value
    snap = {
        "scores": {"class": type(sheet).__name__, "settleable": sheet.settleable, **scores},
    }
    return json.loads(json.dumps(snap))  # Pair → liste, sayısal anahtar → metin: dosyadakiyle aynı biçim


@pytest.fixture(scope="module")
def golden() -> dict:
    if os.getenv("REGEN_STATUS_GOLDEN") == "1":
        data = {_key(p): _snapshot(p) for p in PATHS}
        # Fixture başına bir satır: fark okunur kalsın
        lines = [f" {json.dumps(k)}: {json.dumps(data[k], ensure_ascii=False, sort_keys=True)}" for k in sorted(data)]
        GOLDEN.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def test_golden_covers_every_fixture(golden):
    assert sorted(golden) == sorted(_key(p) for p in PATHS)
    assert {k.split("/")[0] for k in golden} == set(sport_slugs())


@pytest.mark.parametrize("path", PATHS, ids=_key)
def test_fixture_matches_golden(path, golden):
    assert _snapshot(path) == golden[_key(path)]
