"""Tests for the C2 active render profile file, through the MCP layer and a fake engine."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ue_render_profiles_toolset import active_profile as ap
from ue_render_profiles_toolset import adapter, mcp
from ue_render_profiles_toolset.core.catalog import load_catalog, load_profiles
from ue_render_profiles_toolset.core.profile import resolve_profile
from ue_render_profiles_toolset.errors import ProfileError
from ue_render_profiles_toolset.session import reset_session

SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "c2-active-render-profile.v1.schema.json"


def clock() -> datetime:
    return datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


class FakeEngine:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.values: dict[str, float] = {}
        self.ignore: set[str] = set()
        self.catalog = load_catalog()
        self.Paths = SimpleNamespace(
            project_saved_dir=lambda: str(root / "Saved"),
            project_config_dir=lambda: str(root / "Config"),
        )
        self.SystemLibrary = SimpleNamespace(
            get_console_variable_int_value=lambda n: int(self.values.get(n, 0)),
            get_console_variable_float_value=lambda n: float(self.values.get(n, 0)),
            execute_console_command=self._exec,
        )
        self.UnrealEditorSubsystem = object

    def get_editor_subsystem(self, cls: Any) -> Any:
        return SimpleNamespace(get_editor_world=lambda: "world")

    def _exec(self, world: Any, command: str) -> None:
        name, text = command.split(" ")
        if name in self.ignore:
            return
        spec = self.catalog.get(name)
        assert spec is not None
        self.values[name] = int(float(text)) if spec.type == "int" else float(text)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[FakeEngine]:
    reset_session()
    yield FakeEngine(tmp_path)
    reset_session()


def active_file(eng: FakeEngine) -> Path:
    return eng.root / "Saved" / "RenderProfiles" / "active_profile.json"


NAMES = sorted(load_profiles())
PROFILE_A = NAMES[0]
PROFILE_B = NAMES[-1]


def test_known_answer_and_order_independence() -> None:
    first = [{"name": "a", "value": "1"}, {"name": "b", "value": "2"}]
    expected = hashlib.sha256(b'[{"name":"a","value":"1"},{"name":"b","value":"2"}]').hexdigest()
    assert ap.values_sha256(first) == expected
    assert ap.values_sha256(list(reversed(first))) == expected
    assert ap.values_sha256([]) == hashlib.sha256(b"[]").hexdigest()


def test_non_ascii_is_hashed_as_utf8() -> None:
    items = [{"name": "é", "value": "ü"}]
    expected = hashlib.sha256('[{"name":"é","value":"ü"}]'.encode()).hexdigest()
    assert ap.values_sha256(items) == expected


def test_apply_writes_file_with_read_back_values(engine: FakeEngine) -> None:
    data = json.loads(mcp.apply_profile(engine, PROFILE_A, dry_run=False, now=clock))
    assert data["active_profile"]["written"] is True
    record = json.loads(active_file(engine).read_text(encoding="utf-8"))
    assert set(record) == set(ap.RECORD_KEYS)
    assert record["name"] == PROFILE_A
    assert record["engine"] == "unreal"
    assert record["platform"]
    assert record["applied_at"] == "2024-01-02T03:04:05+00:00"
    names = sorted(resolve_profile(PROFILE_A, load_profiles()).cvars)
    assert [item["name"] for item in record["values"]] == sorted(
        n for n in names if engine.catalog.get(n) is not None
    )
    for item in record["values"]:
        assert item["value"] == str(ap.read_values(engine, [item["name"]])[item["name"]])
    assert record["values_sha256"] == ap.values_sha256(record["values"])
    ap.validate_record(record)


def test_dry_run_neither_creates_nor_changes_file(engine: FakeEngine) -> None:
    mcp.apply_profile(engine, PROFILE_A, dry_run=True, now=clock)
    assert not active_file(engine).exists()
    mcp.apply_profile(engine, PROFILE_A, dry_run=False, now=clock)
    before = active_file(engine).read_bytes()
    mcp.apply_profile(engine, PROFILE_B, dry_run=True, now=clock)
    assert active_file(engine).read_bytes() == before


def test_mismatch_does_not_claim_profile(engine: FakeEngine) -> None:
    plan = json.loads(mcp.apply_profile(engine, PROFILE_A, dry_run=True))
    assert plan["commands"]
    engine.ignore.add(plan["commands"][0].split(" ")[0])
    data = json.loads(mcp.apply_profile(engine, PROFILE_A, dry_run=False, now=clock))
    assert data["mismatched"]
    assert data["active_profile"]["written"] is False
    assert not active_file(engine).exists()


def test_failed_apply_writes_nothing(engine: FakeEngine) -> None:
    data = json.loads(mcp.apply_profile(engine, "no-such-profile", dry_run=False, now=clock))
    assert "error" in data
    assert not active_file(engine).exists()


def test_revert_to_initial(engine: FakeEngine) -> None:
    mcp.apply_profile(engine, PROFILE_A, dry_run=False, now=clock)
    data = json.loads(mcp.revert_last(engine, dry_run=False, now=clock))
    assert data["active_profile"]["initial"] is True
    assert "active profile is initial" in data["summary"]
    record = json.loads(active_file(engine).read_text(encoding="utf-8"))
    assert record["name"] == "initial"
    for item in record["values"]:
        assert item["value"] == str(ap.read_values(engine, [item["name"]])[item["name"]])
    ap.validate_record(record)


def test_revert_to_previous_profile(engine: FakeEngine) -> None:
    mcp.apply_profile(engine, PROFILE_A, dry_run=False, now=clock)
    mcp.apply_profile(engine, PROFILE_B, dry_run=False, now=clock)
    data = json.loads(mcp.revert_last(engine, dry_run=False, now=clock))
    assert data["active_profile"]["initial"] is False
    record = json.loads(active_file(engine).read_text(encoding="utf-8"))
    assert record["name"] == PROFILE_A


def test_revert_after_an_editor_restart_does_not_claim_the_old_profile(engine: FakeEngine) -> None:
    mcp.apply_profile(engine, PROFILE_A, dry_run=False, now=clock)
    engine.values.clear()  # the snapshots are on disk, the console variables are not
    reset_session()
    mcp.apply_profile(engine, PROFILE_B, dry_run=False, now=clock)
    data = json.loads(mcp.revert_last(engine, dry_run=False, now=clock))
    assert data["active_profile"]["name"] == "unknown"
    assert data["active_profile"]["initial"] is False
    record = json.loads(active_file(engine).read_text(encoding="utf-8"))
    assert record["name"] == "unknown"


def test_a_profile_that_no_longer_exists_is_not_active(engine: FakeEngine) -> None:
    assert adapter.profile_is_active(engine, "gone") is False


def test_revert_dry_run_and_empty(engine: FakeEngine) -> None:
    assert "error" in json.loads(mcp.revert_last(engine, dry_run=False, now=clock))
    mcp.apply_profile(engine, PROFILE_A, dry_run=False, now=clock)
    before = active_file(engine).read_bytes()
    data = json.loads(mcp.revert_last(engine, dry_run=True, now=clock))
    assert "active_profile" not in data
    assert active_file(engine).read_bytes() == before


def test_revert_mismatch_writes_nothing(engine: FakeEngine) -> None:
    mcp.apply_profile(engine, PROFILE_A, dry_run=False, now=clock)
    before = active_file(engine).read_bytes()
    plan = json.loads(mcp.revert_last(engine, dry_run=True))
    assert plan["commands"]
    engine.ignore.add(plan["commands"][0].split(" ")[0])
    data = json.loads(mcp.revert_last(engine, dry_run=False, now=clock))
    assert data["active_profile"]["written"] is False
    assert active_file(engine).read_bytes() == before


def test_replace_failure_keeps_previous_file(
    engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    mcp.apply_profile(engine, PROFILE_A, dry_run=False, now=clock)
    before = active_file(engine).read_bytes()

    def boom(src: Any, dst: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(ap.os, "replace", boom)
    data = json.loads(mcp.apply_profile(engine, PROFILE_B, dry_run=False, now=clock))
    assert data["active_profile"]["written"] is False
    assert active_file(engine).read_bytes() == before
    assert not active_file(engine).with_suffix(".tmp").exists()


def test_literals_path_and_os_replace(engine: FakeEngine) -> None:
    """Acceptance: RenderProfiles/active_profile.json, written through os.replace."""
    assert ap.ACTIVE_DIR_NAME + "/" + ap.ACTIVE_FILE_NAME == "RenderProfiles/active_profile.json"
    assert ap.os.replace is __import__("os").replace


def test_write_failure_keeps_settings(engine: FakeEngine, monkeypatch: pytest.MonkeyPatch) -> None:
    """Acceptance test write-failure-keeps-settings."""

    def boom(src: Any, dst: Any) -> None:
        raise OSError("read-only")

    monkeypatch.setattr(ap.os, "replace", boom)
    data = json.loads(mcp.apply_profile(engine, PROFILE_A, dry_run=False, now=clock))
    assert data["active_profile"]["written"] is False
    assert "not written" in data["active_profile"]["warning"]
    assert data["commands_executed"] > 0
    assert any(value != 0 for value in engine.values.values())
    assert not active_file(engine).exists()


def test_unknown_saved_dir(engine: FakeEngine) -> None:
    def fail() -> str:
        raise RuntimeError("no project")

    engine.Paths.project_saved_dir = fail  # type: ignore[assignment]
    assert ap.active_profile_path(engine) is None
    out = ap.record_active(engine, "x", [], "src", clock)
    assert out["written"] is False
    assert "Saved folder unknown" in out["warning"]


def test_record_active_reports_invalid_name(engine: FakeEngine) -> None:
    out = ap.record_active(engine, "n" * 121, [], "src", clock)
    assert out["written"] is False
    assert not active_file(engine).exists()


def test_read_values_skips_unknown_and_unreadable(engine: FakeEngine) -> None:
    name = sorted(engine.catalog.cvars)[0]

    def fail(n: str) -> int:
        raise RuntimeError("missing")

    engine.SystemLibrary.get_console_variable_int_value = fail  # type: ignore[assignment]
    engine.SystemLibrary.get_console_variable_float_value = fail  # type: ignore[assignment]
    assert ap.read_values(engine, ["not.a.cvar", name]) == {}


def test_default_clock_and_platform(engine: FakeEngine) -> None:
    out = ap.record_active(engine, "x", [], "src")
    assert out["written"] is True
    record = json.loads(active_file(engine).read_text(encoding="utf-8"))
    assert record["values"] == []
    assert 1 <= len(ap.current_platform()) <= 60


def good_record() -> dict[str, Any]:
    return ap.build_record("p", {"r.A": 1, "r.B": 0.5}, "2024-01-02T03:04:05+00:00", "s", "Linux")


def test_build_record_keeps_string_form() -> None:
    record = good_record()
    assert record["values"] == [
        {"name": "r.A", "value": "1"},
        {"name": "r.B", "value": "0.5"},
    ]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r.pop("source"),
        lambda r: r.update(extra=1),
        lambda r: r.update(name=""),
        lambda r: r.update(name="n" * 121),
        lambda r: r.update(platform=""),
        lambda r: r.update(platform="p" * 61),
        lambda r: r.update(source="s" * 201),
        lambda r: r.update(source=5),
        lambda r: r.update(engine="godot"),
        lambda r: r.update(values="x"),
        lambda r: r.update(values=[1]),
        lambda r: r.update(values=[{"name": "a"}]),
        lambda r: r.update(values=[{"name": "", "value": 1}]),
        lambda r: r.update(values=[{"name": "a", "value": None}]),
        lambda r: r.update(values_sha256="abc"),
        lambda r: r.update(values_sha256="0" * 64),
        lambda r: r.update(values_sha256=5),
        lambda r: r.update(applied_at="yesterday"),
        lambda r: r.update(applied_at=5),
    ],
)
def test_validate_record_rejects(mutate: Any) -> None:
    record = good_record()
    mutate(record)
    with pytest.raises(ProfileError):
        ap.validate_record(record)


def test_validate_record_rejects_non_object() -> None:
    with pytest.raises(ProfileError):
        ap.validate_record([])


def test_validate_record_rejects_too_many_values() -> None:
    record = good_record()
    record["values"] = [{"name": "a", "value": "1"}] * (ap.MAX_VALUES + 1)
    with pytest.raises(ProfileError):
        ap.validate_record(record)


def test_schema_matches_record_shape() -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(ap.RECORD_KEYS) == set(schema["properties"])
    assert schema["properties"]["engine"]["enum"] == list(ap.ENGINES)
    assert set(good_record()) == set(schema["required"])


def test_write_record_cleans_up_on_failure(tmp_path: Path) -> None:
    blocker = tmp_path / "blocked"
    blocker.write_text("file", encoding="utf-8")
    with pytest.raises(OSError):
        ap.write_record(blocker / "sub" / "active_profile.json", good_record())


def test_schema_is_the_published_contract() -> None:
    """The copy must stay byte-identical (LF) to the shared C2 contract."""
    content = SCHEMA.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == (
        "8b00fdd82eea7779eea23f6070f87bacb40a10f3be597dfbbdb044ebf915f14e"
    )
