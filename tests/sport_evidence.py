"""
Her sporun maç sayfasının istediği detay uç noktaları ve aldığı yanıtlar: tests/fixtures/sport_slices/evidence.json
kanıt tablosu ve dilim kayıt defterinin (sofascore_scraper/sports.py, DETAIL_SLICES) ondan çıkan kuralları.

Ağ yok: yalnızca commit edilmiş tests/fixtures/sport_slices/evidence.json okunur; tests/test_sport_slices.py
kayıt defterinin bu kanıt tablosuna uyduğunu denetler.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable

EVIDENCE_FILE = Path(__file__).resolve().parent / "fixtures" / "sport_slices" / "evidence.json"

# Onarılmış keşif koşuları: yalnızca bunların maç sayfaları yokluk kanıtıdır.
REPAIRED_RUNS = frozenset({"lv-20261009", "lv-20261009b", "lv-20261009c", "lv-20261009d"})

# Maçın durumu, olayın status.type'ından: bitmiş, başlamış (canlı) ya da başlamamış
FINISHED, LIVE, NOT_STARTED = "finished", "live", "notstarted"

# Sayfa açılınca istenen dilimler: eksiksiz yüklenmiş canlı ya da bitmiş maç sayfasında hiç istenmezse o sporda
# yoktur. H2H ve seriler (team-streaks) bitmiş maçta ayrı sekmededir; onlarda yokluk kanıt sayılmaz.
PAGE_LOAD_ENDPOINTS = frozenset({"/statistics", "/lineups", "/incidents"})

# Kanıta göre dilimin bir spordaki yeri
REQUIRED = "required"  # bitmiş maçta veriyle yanıtlandı, bitmiş maçta hiç 404 almadı
OPTIONAL = "optional"  # başlamış maçta 404 aldı ve bitmiş maçta hep veriyle gelmedi
OPEN_DATA = "open_data"  # yalnızca bitmemiş maçta veriyle yanıtlandı
ABSENT = "absent"  # sayfa açılınca istenen dilim, eksiksiz yüklenmiş canlı ya da bitmiş sayfada hiç istenmedi
UNKNOWN = "unknown"  # kanıt yok ya da yetersiz (sayfası açılmadı, 403, yarım yüklendi, yalnızca başlamamış maç)


def load() -> Dict[str, Any]:
    with open(EVIDENCE_FILE, encoding="utf-8") as f:
        return json.load(f)


def verdict(evidence: Dict[str, Any], sport: str, endpoint: str) -> str:
    """Kanıta göre `endpoint`'in (ör. "/statistics") `sport`taki yeri: REQUIRED, OPTIONAL, OPEN_DATA, ABSENT, UNKNOWN."""
    codes: Iterable[str] = evidence["answers"].get(sport, {}).get(endpoint, ())
    pairs = {tuple(code.split(":", 1)) for code in codes}
    finished_data = (FINISHED, "200") in pairs
    finished_404 = (FINISHED, "404") in pairs
    started_404 = finished_404 or (LIVE, "404") in pairs
    if finished_data and not finished_404:
        return REQUIRED
    if started_404 or finished_data:
        return OPTIONAL
    if any(state == "200" for _s, state in pairs):
        return OPEN_DATA
    if not pairs and endpoint in PAGE_LOAD_ENDPOINTS and any(
            page["complete"] and page["state"] in (FINISHED, LIVE) for page in evidence["pages"].get(sport, ())):
        return ABSENT
    return UNKNOWN
