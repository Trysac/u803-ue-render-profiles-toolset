"""In-editor smoke test (NOT collected by pytest). Run inside Unreal Editor 5.8 with the plugin on.

Output Log > Cmd > Python:  py "<repo>/tests/ue_smoke.py"
It writes ``<Project>/Saved/Smoke/u803-ue-render-profiles-toolset.json`` with one entry per step and
an evidence copy ``evidence-<repo>-<date>.json`` (repo, commit, engine, date, passed, total, steps)
with every local path removed. The first step, "registry", confirms in the Unreal Toolset Registry
that the four toolsets and the seven RenderProfilesToolset functions are registered.
It changes CVars of the running editor only between "apply real" and "revert real" and checks that
every whitelisted CVar is back to its starting value. It writes no Config file (the ini export is a
dry run) and it never deletes anything. The session file under
``Saved/RenderProfilesToolset/`` is updated by the real apply and revert.
"""

import json
import os
import re
import time
import traceback
from pathlib import Path

import unreal

REPO = "u803-ue-render-profiles-toolset"
PROFILE = "lumen-lite-6gb"
LEVELS = {"Low": "lumen-lite-6gb", "Medium": "balanced", "High": "trailer-max"}

REQUIRED_TOOLSETS = {
    "AssetIntakeToolset": (),
    "CaptureToolset": (),
    "RenderProfilesToolset": (
        "list_profiles",
        "describe_profile",
        "snapshot_current",
        "diff_profiles",
        "apply_profile",
        "revert_last",
        "export_scalability_ini",
    ),
    "PerfProbeToolset": (),
}

_HEX40 = re.compile(r"^[0-9a-f]{40}$")
# Paths may hold spaces: a quoted path ends at its quote, a bare one at its last folder and name.
_START = r"(?:\b[A-Za-z]:/|(?<![:\w/])//|/(?:Users|home|root|tmp)/)"
_QUOTED = re.compile(r"(?<=[\"'])" + _START + r"[^\"'\n]*")
_BARE = re.compile(_START + r"(?:[^/<>\"'\n]*/)*[^\s<>\"']*")
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def _last(name):
    return str(name).rsplit(".", 1)[-1]


def _registry_failure(message, missing=()):
    return {
        "error": {"code": "registry_incomplete", "message": message[:200]},
        "missing": list(missing),
    }


def check_registry(unreal_mod):
    """Check the Toolset Registry; return a result dict, with an ``error`` key when it fails."""
    try:
        raw = unreal_mod.ToolsetRegistry.get_all_toolset_json_schemas()
    except Exception as exc:  # the registry may be absent in this engine build
        return _registry_failure(f"registry unavailable: {type(exc).__name__}")
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return _registry_failure("registry JSON unreadable")
    if not isinstance(data, list):
        return _registry_failure("registry JSON is not an array")
    found = {}
    for entry in data:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        tools = found.setdefault(_last(entry["name"]), set())
        listed = entry.get("tools")
        for tool in listed if isinstance(listed, list) else []:
            tool_name = tool.get("name") if isinstance(tool, dict) else tool
            if isinstance(tool_name, str):
                tools.add(_last(tool_name))
    missing = []
    for toolset, functions in REQUIRED_TOOLSETS.items():
        if toolset not in found:
            missing.append(toolset)
            continue
        missing.extend(f"{toolset}.{fn}" for fn in functions if fn not in found[toolset])
    if missing:
        return _registry_failure("missing: " + ", ".join(missing), missing)
    return {
        "summary": "all four toolsets and the seven RenderProfilesToolset functions registered",
        "toolsets": sorted(REQUIRED_TOOLSETS),
    }


def run_step(results, name, fn):
    """Run one step, append its record to results and return the parsed result."""
    started = time.time()
    try:
        value = fn()
        parsed = json.loads(value) if isinstance(value, str) else value
        ok = not (isinstance(parsed, dict) and "error" in parsed)
        results.append({"step": name, "ok": ok, "result": parsed})
    except Exception:  # the smoke test records every failure instead of stopping
        results.append({"step": name, "ok": False, "error": traceback.format_exc()[-2000:]})
    results[-1]["seconds"] = round(time.time() - started, 3)
    return results[-1].get("result")


def sanitize_text(text):
    """Remove local paths, backslashes, quotes and control characters from a string."""
    out = text.replace("\\", "/")
    out = _BARE.sub("<path>", _QUOTED.sub("<path>", out))
    return _CTRL.sub(" ", out.replace('"', "'").replace("\n", " | "))


def sanitize(value):
    """Apply sanitize_text to every string of a JSON-like structure."""
    if isinstance(value, str):
        return sanitize_text(value)
    if isinstance(value, dict):
        return {sanitize_text(str(k)): sanitize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    return value


def _packed_ref(git, ref):
    try:
        lines = (git / "packed-refs").read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return ""
    for line in lines:
        parts = line.split(" ", 1)
        if len(parts) == 2 and parts[1].strip() == ref:
            return parts[0]
    return ""


def read_commit(root, environ=None):
    """Return the 40-hex commit from the environment or .git files, or None when unknown."""
    env = os.environ if environ is None else environ
    for key in ("UE_SMOKE_COMMIT", "GITHUB_SHA"):
        value = env.get(key, "").strip().lower()
        if _HEX40.match(value):
            return value
    git = Path(root) / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref: "):
            ref = head[5:].strip()
            if ".." in ref:
                return None
            try:
                value = (git / ref).read_text(encoding="utf-8").strip()
            except OSError:
                value = _packed_ref(git, ref)
        else:
            value = head
    except (OSError, ValueError):
        return None
    value = value.lower()
    return value if _HEX40.match(value) else None


def build_evidence(results, engine, commit, date):
    """Build the sanitized evidence document."""
    report = {
        "repo": REPO,
        "commit": commit,
        "engine": engine,
        "date": date,
        "passed": sum(r["ok"] for r in results),
        "total": len(results),
        "steps": results,
    }
    return sanitize(report)


def main() -> None:
    out_dir = Path(unreal.Paths.project_saved_dir()) / "Smoke"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    memo = {}

    def step(name, fn):
        return run_step(results, name, fn)

    step("registry", lambda: check_registry(unreal))

    class _NoMcp:
        def __getattr__(self, name):
            raise RuntimeError("ue_render_profiles_toolset is not importable")

    mcp = _NoMcp()
    try:
        from ue_render_profiles_toolset import mcp as mcp_module

        mcp = mcp_module
    except ImportError:
        step(
            "package import",
            lambda: {"error": {"code": "import_failed", "message": "ue_render_profiles_toolset"}},
        )

    def unchanged():
        after = json.loads(mcp.snapshot_current(unreal))["values"]
        before = memo.get("before", {})
        changed = {
            k: [before.get(k), after.get(k)] for k in before if before.get(k) != after.get(k)
        }
        if changed:
            return {
                "error": {"code": "not_restored", "message": "cvars differ"},
                "changed": changed,
            }
        return {"summary": f"{len(before)} cvars equal to the starting snapshot"}

    step(
        "api: console and paths",
        lambda: {
            "summary": "api names resolved",
            "get_int": hasattr(unreal.SystemLibrary, "get_console_variable_int_value"),
            "get_float": hasattr(unreal.SystemLibrary, "get_console_variable_float_value"),
            "execute": hasattr(unreal.SystemLibrary, "execute_console_command"),
            "editor_subsystem": hasattr(unreal, "UnrealEditorSubsystem"),
            "config_dir": str(unreal.Paths.project_config_dir()),
        },
    )
    step(
        "toolset module imports",
        lambda: {"module": __import__("render_profiles_toolset_mcp").__name__},
    )
    step("list profiles", lambda: mcp.list_profiles(unreal))
    snap = step("snapshot", lambda: mcp.snapshot_current(unreal))
    memo["before"] = (snap or {}).get("values", {})
    step("describe", lambda: mcp.describe_profile(unreal, PROFILE))
    step("diff vs current", lambda: mcp.diff_profiles(unreal, PROFILE, "current"))
    step("apply dry run", lambda: mcp.apply_profile(unreal, PROFILE))
    step("apply real", lambda: mcp.apply_profile(unreal, PROFILE, dry_run=False))
    step("revert dry run", lambda: mcp.revert_last(unreal))
    step("revert real", lambda: mcp.revert_last(unreal, dry_run=False))
    step("all cvars restored", unchanged)
    step("export ini dry run", lambda: mcp.export_scalability_ini(unreal, json.dumps(LEVELS)))

    engine = unreal.SystemLibrary.get_engine_version()
    report = {
        "repo": REPO,
        "engine": engine,
        "passed": sum(r["ok"] for r in results),
        "total": len(results),
        "steps": results,
    }
    target = out_dir / f"{REPO}.json"
    target.write_text(json.dumps(report, indent=2), encoding="utf-8")

    date = time.strftime("%Y-%m-%d", time.gmtime())
    commit = read_commit(Path(__file__).resolve().parents[1])
    evidence = build_evidence(results, engine, commit, date)
    evidence_path = out_dir / f"evidence-{REPO}-{date}.json"
    evidence_path.write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    unreal.log(f"[smoke] {REPO}: {report['passed']}/{report['total']} ok -> {target}")
    unreal.log(f"[smoke] evidence copy: {evidence_path.name}")


if __name__ != "ue_smoke_under_test":
    main()
