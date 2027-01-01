"""Tests for the registry step and the evidence copy of tests/ue_smoke.py (fake unreal module)."""

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

SMOKE = Path(__file__).resolve().parent / "ue_smoke.py"
FUNCS = [
    "list_profiles",
    "describe_profile",
    "snapshot_current",
    "diff_profiles",
    "apply_profile",
    "revert_last",
    "export_scalability_ini",
]
LEAK = re.compile(r"[A-Za-z]:[\\/]|\\|/Users/|/home/")


def registry(drop: str | None = None, skip_toolset: str | None = None) -> list[dict[str, Any]]:
    sets = {
        "asset_intake.AssetIntakeToolset": ["intake"],
        "pkg.toolsets.capture.CaptureToolset": ["shot"],
        "render_profiles_toolset_mcp.RenderProfilesToolset": FUNCS,
        "perf.PerfProbeToolset": ["probe"],
    }
    out = []
    for name, tools in sets.items():
        last = name.rsplit(".", 1)[-1]
        if last == skip_toolset:
            continue
        kept = [t for t in tools if t != drop]
        out.append(
            {
                "name": name,
                "description": "localized",
                "tools": [{"name": f"{name}.{t}"} for t in kept],
            }
        )
    return out


def fake_unreal(saved: Path, reg: Any = None, raw: str | None = None) -> ModuleType:
    payload = raw if raw is not None else json.dumps(registry() if reg is None else reg)
    mod = ModuleType("unreal")
    mod.ToolsetRegistry = SimpleNamespace(get_all_toolset_json_schemas=lambda: payload)  # type: ignore[attr-defined]
    mod.Paths = SimpleNamespace(  # type: ignore[attr-defined]
        project_saved_dir=lambda: str(saved),
        project_config_dir=lambda: "C:\\Users\\me\\Proj\\Config",
    )
    mod.SystemLibrary = SimpleNamespace(get_engine_version=lambda: "5.8.4-test")  # type: ignore[attr-defined]
    mod.log = lambda message: None  # type: ignore[attr-defined]
    return mod


def load(monkeypatch: pytest.MonkeyPatch, fake: ModuleType) -> Any:
    monkeypatch.setitem(sys.modules, "unreal", fake)
    spec = importlib.util.spec_from_file_location("ue_smoke_under_test", SMOKE)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_all_present_passes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = fake_unreal(tmp_path)
    smoke = load(monkeypatch, fake)
    results: list[dict[str, Any]] = []
    smoke.run_step(results, "registry", lambda: smoke.check_registry(fake))
    assert results[0]["ok"] is True


def test_missing_function_fails_naming_it(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = fake_unreal(tmp_path, registry(drop="apply_profile"))
    smoke = load(monkeypatch, fake)
    results: list[dict[str, Any]] = []
    smoke.run_step(results, "registry", lambda: smoke.check_registry(fake))
    assert results[0]["ok"] is False
    assert "RenderProfilesToolset.apply_profile" in results[0]["result"]["error"]["message"]


@pytest.mark.parametrize(
    "missing", ["AssetIntakeToolset", "CaptureToolset", "RenderProfilesToolset", "PerfProbeToolset"]
)
def test_missing_toolset_fails_naming_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, missing: str
) -> None:
    fake = fake_unreal(tmp_path, registry(skip_toolset=missing))
    smoke = load(monkeypatch, fake)
    result = smoke.check_registry(fake)
    assert missing in result["error"]["message"]
    assert missing in result["missing"]


def test_unqualified_and_string_tool_names(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    reg = [
        {"name": n, "tools": FUNCS if n == "RenderProfilesToolset" else ["x"]}
        for n in (
            "AssetIntakeToolset",
            "CaptureToolset",
            "RenderProfilesToolset",
            "PerfProbeToolset",
        )
    ]
    reg.append({"name": 5, "tools": []})  # type: ignore[dict-item]
    reg.append({"name": "Other", "tools": "bad"})  # type: ignore[dict-item]
    reg.append("junk")  # type: ignore[arg-type]
    fake = fake_unreal(tmp_path, reg)
    smoke = load(monkeypatch, fake)
    assert "error" not in smoke.check_registry(fake)


@pytest.mark.parametrize("raw", ["not json", "{}", "null"])
def test_bad_registry_payloads(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, raw: str) -> None:
    fake = fake_unreal(tmp_path, raw=raw)
    smoke = load(monkeypatch, fake)
    assert smoke.check_registry(fake)["error"]["code"] == "registry_incomplete"


def test_registry_unavailable(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = fake_unreal(tmp_path)
    smoke = load(monkeypatch, fake)
    assert "unavailable" in smoke.check_registry(SimpleNamespace())["error"]["message"]


def test_sanitize_paths_with_spaces(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    smoke = load(monkeypatch, fake_unreal(tmp_path))
    for sample in (
        'File "C:\\Users\\Bob Lee\\my game\\x y.py", line 3',
        "cannot open C:/Users/Bob Lee/my game/x.py",
        "cannot open /home/bob lee/my game/x.py",
        "cannot open \\\\server\\Bob Lee\\x.py",
    ):
        out = smoke.sanitize_text(sample)
        assert "<path>" in out
        for leaked in ("Bob", "bob", "Lee", "lee", "game", "server", "x.py", "y.py"):
            assert leaked not in out, out


def test_sanitize_helpers(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    smoke = load(monkeypatch, fake_unreal(tmp_path))
    text = 'File "C:\\Users\\me\\a.py", line 1\n  at /home/runner/x.py and /Users/bob/y \t end D:/Proj/z'
    out = smoke.sanitize_text(text)
    assert not LEAK.search(out)
    assert "\n" not in out
    data = smoke.sanitize({"k\\": ["/home/a/b", 3, ("E:\\x",)], "n": None})
    assert not LEAK.search(json.dumps(data, ensure_ascii=False))
    assert data["n"] is None


def test_sanitize_unc_and_embedded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    smoke = load(monkeypatch, fake_unreal(tmp_path))
    out = smoke.sanitize_text("bad \\\\server\\share\\f.txt and x/home/y and a/Users/z /root/q")
    assert not LEAK.search(out)
    assert "server" not in out


def test_read_commit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    smoke = load(monkeypatch, fake_unreal(tmp_path))
    sha = "a" * 40
    assert smoke.read_commit(tmp_path, {"UE_SMOKE_COMMIT": sha.upper()}) == sha
    assert smoke.read_commit(tmp_path, {"GITHUB_SHA": sha}) == sha
    assert smoke.read_commit(tmp_path, {}) is None  # no .git
    git = tmp_path / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    assert smoke.read_commit(tmp_path, {}) is None  # ref unresolved
    (git / "refs" / "heads" / "main").write_text(sha + "\n", encoding="utf-8")
    assert smoke.read_commit(tmp_path, {}) == sha
    (git / "refs" / "heads" / "main").unlink()
    (git / "packed-refs").write_text(
        f"# pack\n{'b' * 40} refs/heads/other\n{sha} refs/heads/main\n", encoding="utf-8"
    )
    assert smoke.read_commit(tmp_path, {}) == sha
    (git / "HEAD").write_text("ref: refs/../x\n", encoding="utf-8")
    assert smoke.read_commit(tmp_path, {}) is None
    (git / "HEAD").write_text(sha + "\n", encoding="utf-8")
    assert smoke.read_commit(tmp_path, {}) == sha
    (git / "HEAD").write_text("zzz\n", encoding="utf-8")
    assert smoke.read_commit(tmp_path, {}) is None


def run_main(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: ModuleType
) -> tuple[dict[str, Any], dict[str, Any], str]:
    smoke = load(monkeypatch, fake)
    smoke.main()
    smoke_dir = tmp_path / "Smoke"
    report = json.loads(
        (smoke_dir / "u803-ue-render-profiles-toolset.json").read_text(encoding="utf-8")
    )
    files = list(smoke_dir.glob("evidence-*.json"))
    assert len(files) == 1
    raw = files[0].read_text(encoding="utf-8")
    return report, json.loads(raw), raw


def test_main_registry_first_and_evidence(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    report, evidence, raw = run_main(monkeypatch, tmp_path, fake_unreal(tmp_path))
    assert report["steps"][0]["step"] == "registry"
    assert report["steps"][0]["ok"] is True
    names = [s["step"] for s in report["steps"]]
    assert names.index("registry") < names.index("toolset module imports")
    assert set(report) == {"repo", "engine", "passed", "total", "steps"}
    assert set(evidence) == {"repo", "commit", "engine", "date", "passed", "total", "steps"}
    assert evidence["engine"] == "5.8.4-test"
    assert evidence["total"] == len(evidence["steps"])
    assert not LEAK.search(raw)


def test_main_continues_after_registry_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = fake_unreal(tmp_path, registry(drop="revert_last"))
    report, evidence, raw = run_main(monkeypatch, tmp_path, fake)
    assert report["steps"][0]["ok"] is False
    assert "RenderProfilesToolset.revert_last" in report["steps"][0]["result"]["error"]["message"]
    assert len(report["steps"]) > 5
    assert evidence["passed"] < evidence["total"]
    assert not LEAK.search(raw)
