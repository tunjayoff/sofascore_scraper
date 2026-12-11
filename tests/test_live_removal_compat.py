"""
Canlı izlemenin kaldırılmasından sonra yükseltme uyumluluğu testleri.

Mevcut bir kullanıcı hiçbir işlem yapmadan ve veri kaybetmeden yükseltebilmelidir:
  * eski `sofascore.toml`, `overrides.json`, `SOFASCORE_LIVE__*`, `WATCH_MAX_EVENT_POLLS`, `[[follow]]`
    içindeki `live = true` hata yerine `retired_setting` (veya `legacy_name`) uyarısıyla yüklenir;
  * `events = ["live.*"]` içeren eski bir `[[sink]]` uygulamayı durdurmaz;
  * `state.db`'de `follows.live = 1` satırları, `watch_state` satırları ve `stream_events`'te eski `live`
    satırları bulunan bir veri dizini açılır, güncellenir, okunur, budanır, yedeklenir ve geri yüklenir;
  * eski `live` akış satırları `ssc events` ve sink'ler tarafından teslim edilmez;
  * günlük budaması sink yoksa da `ssc serve` içinde çalışmayı sürdürür;
  * 2.x `--watch*` bayrakları kaldırıldığını söyler (`ssc watch`ı önermez), `ssc watch` bilinmeyen komuttur;
  * API v1 `POST`/`PATCH /follows` gövdesindeki `live` alanı mevcut bilinmeyen-alan kuralına (`extra="forbid"`) uyar.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, List

import pytest
from fastapi.testclient import TestClient

from sofascore_scraper import sinks
from sofascore_scraper.cli import removed_flags
from sofascore_scraper.config import loader
from sofascore_scraper.config import overrides as config_overrides
from sofascore_scraper.store import FollowSpec, StreamEvent, open_store
from test_cli_skeleton import CliRunner

import test_cli_skeleton as skeleton

cli = skeleton.cli
box = skeleton.box


def _load(tmp_path: Path, *, toml: str | None = None, overrides: dict[str, Any] | None = None,
          env: dict[str, str] | None = None) -> loader.LoadedSettings:
    config_file = None
    if toml is not None:
        config_file = tmp_path / "sofascore.toml"
        config_file.write_text(toml, encoding="utf-8")
    overrides_file = None
    if overrides is not None:
        overrides_file = tmp_path / "overrides.json"
        overrides_file.write_text(json.dumps(overrides), encoding="utf-8")
    return loader.load_settings(
        config_file=config_file,
        overrides_file=overrides_file,
        environ=env or {},
        dotenv_values={},
    )


# --- yapılandırma uyumluluğu ------------------------------------------------------------------------


def test_old_toml_live_section_loads_with_retired_warnings(tmp_path: Path) -> None:
    toml = (
        "schema = 1\n"
        "[live]\n"
        'source = "direct"\n'
        "poll_interval_seconds = 15\n"
        'detail_slices = ["statistics"]\n'
        "detail_interval_seconds = 10\n"
        "max_event_polls = 30\n"
    )
    loaded = _load(tmp_path, toml=toml)
    codes = [w.code for w in loaded.warnings]
    assert codes == ["retired_setting"] * 5
    assert "live_direct_source" not in codes
    assert loaded.settings == _load(tmp_path).settings


def test_empty_toml_live_section_loads_with_retired_warning(tmp_path: Path) -> None:
    loaded = _load(tmp_path, toml="schema = 1\n[live]\n")
    assert [w.code for w in loaded.warnings] == ["retired_setting"]
    assert loaded.settings == _load(tmp_path).settings


def test_old_overrides_live_section_loads_and_allows_saving_other_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SOFASCORE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("SOFASCORE_CONFIG", "none")
    monkeypatch.delenv("SOFASCORE_CLIENT__RATE", raising=False)
    overrides_path = tmp_path / "overrides.json"
    overrides_path.write_text(json.dumps({"live": {"source": "poll", "poll_interval_seconds": 20}}), encoding="utf-8")
    loaded = loader.reload()
    assert [w.code for w in loaded.warnings] == ["retired_setting", "retired_setting"]
    updated = config_overrides.write_overrides({"client.rate": 3.0})
    assert updated.settings.client.rate == 3.0
    assert [w.code for w in updated.warnings] == ["retired_setting", "retired_setting"]


@pytest.mark.parametrize("var,val", [
    ("SOFASCORE_LIVE__SOURCE", "direct"),
    ("SOFASCORE_LIVE__POLL_INTERVAL_SECONDS", "15"),
    ("SOFASCORE_LIVE__DETAIL_SLICES", "statistics"),
    ("SOFASCORE_LIVE__DETAIL_INTERVAL_SECONDS", "10"),
    ("SOFASCORE_LIVE__MAX_EVENT_POLLS", "30"),
])
def test_old_sofascore_live_env_vars_load_with_retired_warning(tmp_path: Path, var: str, val: str) -> None:
    loaded = _load(tmp_path, env={var: val})
    assert [w.code for w in loaded.warnings] == ["retired_setting"]
    assert var in loaded.warnings[0].message


def test_legacy_watch_max_event_polls_warns_as_removed(tmp_path: Path) -> None:
    loaded = _load(tmp_path, env={"WATCH_MAX_EVENT_POLLS": "25"})
    assert [w.code for w in loaded.warnings] == ["legacy_name"]
    assert "nothing (the setting was removed)" in loaded.warnings[0].message


def test_old_follow_with_live_flag_loads_with_retired_warning(tmp_path: Path) -> None:
    toml = (
        "schema = 1\n"
        "[[follow]]\n"
        'name = "Premier League"\n'
        'sport = "football"\n'
        "tournament = 17\n"
        "live = true\n"
    )
    loaded = _load(tmp_path, toml=toml)
    assert len(loaded.settings.follows) == 1
    assert loaded.settings.follows[0].entity_id == 17
    assert [w.code for w in loaded.warnings] == ["retired_setting"]
    assert "live" in loaded.warnings[0].message

    env_loaded = _load(tmp_path, env={
        "SOFASCORE_FOLLOWS": json.dumps([{"tournament": 17, "name": "PL", "sport": "football", "live": True}]),
    })
    assert len(env_loaded.settings.follows) == 1
    assert [w.code for w in env_loaded.warnings] == ["retired_setting"]


def test_old_sink_filtering_live_events_does_not_fail(tmp_path: Path) -> None:
    toml = (
        "schema = 1\n"
        "[[sink]]\n"
        'name = "legacy_live"\n'
        'type = "file"\n'
        f'path = "{(tmp_path / "out.ndjson").as_posix()}"\n'
        'events = ["live.*"]\n'
    )
    loaded = _load(tmp_path, toml=toml)
    built = sinks.build_sinks(loaded.settings.sinks, data_dir=str(tmp_path / "data"))
    assert len(built) == 1 and built[0].name == "legacy_live"


# --- eski state.db uyumluluğu -----------------------------------------------------------------------


def _seed_legacy_live_db(data_dir: Path) -> None:
    """Önceki sürümden kalma `follows.live=1`, `watch_state` ve `stream_events` live satırları yazar."""
    store = open_store(data_dir)
    now = int(time.time())
    with store._state.write() as conn:
        conn.execute(
            "INSERT INTO follows (kind, entity_id, sport, name, seasons, slices_json, live, enabled, origin, "
            "position, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("tournament", 17, "football", "Premier League", "current", None, 1, 1, "api", 0, now, now),
        )
        conn.execute(
            "INSERT INTO watch_state (watcher, event_id, state_json, updated_at) VALUES (?, ?, ?, ?)",
            ("football", 99001, json.dumps({"status": "inprogress"}), now),
        )
        # Eski `live` akışı satırları doğrudan tabloya yazılır (önceki sürümden kalmış)
        conn.execute(
            "INSERT INTO stream_events (stream, ts_ms, type, event_id, sport, tournament_id, source, dedup_key, "
            "payload_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("live", (now - 10 * 86400) * 1000, "live.status_changed", 99001, "football", 17, "poll", "k1",
             json.dumps({"old": "notstarted", "new": "inprogress"})),
        )
        conn.execute(
            "INSERT INTO stream_events (stream, ts_ms, type, event_id, sport, tournament_id, source, dedup_key, "
            "payload_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("live", now * 1000, "live.score_changed", 99001, "football", 17, "poll", "k2",
             json.dumps({"home": 1, "away": 0})),
        )
    store.streams.append("job", [StreamEvent(type="job.finished", data={"state": "succeeded"}, source="job")])


def test_old_database_with_live_follow_and_watch_state_works(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _seed_legacy_live_db(data_dir)
    store = open_store(data_dir)

    # Mevcut live=1 takip okunur ve güncellenir
    listed = store.follows.list()
    assert len(listed) == 1 and listed[0].entity_id == 17 and listed[0].name == "Premier League"
    updated = store.follows.update("tournament", 17, name="PL")
    assert updated.name == "PL"

    # Yeni takip varsayılan live=0 ile eklenir
    added = store.follows.add(FollowSpec(kind="tournament", entity_id=8, name="LaLiga", sport="football"))
    assert added.entity_id == 8

    # Sütun ve tablo yerinde kalır (yıkıcı geçiş yok)
    conn = sqlite3.connect(str(data_dir / ".meta" / "state.db"))
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(follows)")}
        assert "live" in cols
        assert conn.execute("SELECT live FROM follows WHERE entity_id = 17").fetchone()[0] == 1
        assert conn.execute("SELECT live FROM follows WHERE entity_id = 8").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM watch_state").fetchone()[0] == 1
    finally:
        conn.close()


def test_old_live_stream_rows_are_not_delivered_to_cli_or_sinks_and_can_be_pruned(
    tmp_path: Path, cli: CliRunner
) -> None:
    data_dir = tmp_path / "data"
    _seed_legacy_live_db(data_dir)
    store = open_store(data_dir)

    # ssc events: live satırlarını teslim etmez, job satırını verir
    run = cli("events", "--data-dir", data_dir, "--json")
    assert run.exit_code == 0, run.stderr
    assert [e["type"] for e in run.data["events"]] == ["job.finished"]

    ndjson = cli("events", "--data-dir", data_dir)
    assert ndjson.exit_code == 0, ndjson.stderr
    lines = [json.loads(line) for line in ndjson.stdout.splitlines()]
    assert [line["type"] for line in lines[:-1]] == ["job.finished"]
    assert lines[-1]["type"] == "end" and lines[-1]["count"] == 1

    # Sinks: yükseltme öncesi konum 0'daydı; "*" yalnız job.finished alır, "live.*" hiçbir şey almaz
    store.streams.set_cursor("all", 0)
    store.runtime.set("sink:all", {"since_seq": 0})
    store.streams.set_cursor("only_live", 0)
    store.runtime.set("sink:only_live", {"since_seq": 0})
    seen_all: List[str] = []
    seen_live: List[str] = []

    class MemorySink(sinks.BaseSink):
        def __init__(self, name: str, patterns: tuple[str, ...], bucket: List[str]) -> None:
            super().__init__(name, sinks.EventFilter(patterns))
            self._bucket = bucket

        def deliver(self, batch: Any) -> None:
            self._bucket.extend(env.type for env in batch)

    disp = sinks.Dispatcher(store, [
        MemorySink("all", ("*",), seen_all),
        MemorySink("only_live", ("live.*",), seen_live),
    ])
    disp.step(flush=True)
    assert seen_all == ["job.finished"]
    assert seen_live == []
    assert store.streams.cursor("all") == store.streams.head().last_seq
    assert store.streams.cursor("only_live") == store.streams.head().last_seq

    # Budama eski live satırlarını sorunsuz siler
    removed = store.streams.prune(max_age_s=7 * 86400)
    assert removed == 1

    # Yedekleme ve geri yükleme sorunsuz çalışır
    backup = store.backup.create()
    restored_dir = tmp_path / "restored"
    (restored_dir / "backups").mkdir(parents=True)
    (restored_dir / "backups" / backup.name).write_bytes(Path(backup.path).read_bytes())
    open_store(restored_dir).backup.restore(backup.name, force=True)
    restored = open_store(restored_dir)
    assert len(restored.follows.list()) == 1


def test_serve_prunes_stream_log_without_configured_sinks(
    tmp_path: Path, cli: CliRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sofascore_scraper.cli.commands import serve as serve_command

    data_dir = tmp_path / "data"
    _seed_legacy_live_db(data_dir)
    monkeypatch.setenv("SOFASCORE_STORAGE__DATA_DIR", str(data_dir))
    monkeypatch.delenv("SOFASCORE_SINKS", raising=False)
    monkeypatch.setattr(serve_command, "run_server", lambda _opts: time.sleep(0.05))
    run = cli("serve", "--json")
    assert run.exit_code == 0, run.stderr
    conn = sqlite3.connect(str(data_dir / ".meta" / "state.db"))
    try:
        # 10 günlük eski satır budanmış olmalıdır
        remaining = conn.execute("SELECT COUNT(*) FROM stream_events").fetchone()[0]
    finally:
        conn.close()
    assert remaining == 2


# --- CLI bayrakları ve API v1 bilinmeyen alan kuralı ------------------------------------------------


def test_removed_watch_flags_explain_removal_and_ssc_watch_is_unknown(cli: CliRunner) -> None:
    for flags in (["--watch"], ["--watch-hours"], ["--watch", "--event-ids", "--watch-hours"]):
        assert removed_flags.replacement(flags) is None
        msg = removed_flags.message(flags, "ssc")
        assert "live watching was removed" in msg.lower()
        assert "ssc watch" not in msg

    run = cli("watch", "--json")
    assert run.exit_code == 2 and run.error["code"] == "invalid_request"


def test_api_v1_follow_rejects_live_field_via_extra_forbid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from sofascore_scraper.web.app import app

    monkeypatch.setenv("SOFASCORE_STORAGE__DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("SOFASCORE_SERVER__TOKEN", raising=False)
    client = TestClient(app)

    create = client.post("/api/v1/follows", json={
        "kind": "tournament", "entity_id": 17, "name": "Premier League", "sport": "football", "live": True,
    })
    assert create.status_code == 422 and create.json()["error"]["code"] == "invalid_request"

    ok = client.post("/api/v1/follows", json={
        "kind": "tournament", "entity_id": 17, "name": "Premier League", "sport": "football",
    })
    assert ok.status_code == 201 and "live" not in ok.json()["data"]

    patch = client.patch("/api/v1/follows/tournament:17", json={"live": True})
    assert patch.status_code == 422 and patch.json()["error"]["code"] == "invalid_request"
