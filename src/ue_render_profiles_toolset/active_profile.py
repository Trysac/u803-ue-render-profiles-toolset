"""Contract C2 ``active-render-profile.v1``: the file that says which profile is active.

The file lives at ``<ProjectSaved>/RenderProfiles/active_profile.json``. It is written only after a
real apply or revert, always complete (temporary file plus ``os.replace``) or not at all. Values are
the engine's read-back values in their string form, hashed over the list ordered by name.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import platform as _platform
import re
import sys
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ue_render_profiles_toolset.core.catalog import load_catalog
from ue_render_profiles_toolset.core.profile import Number
from ue_render_profiles_toolset.errors import CODE_INVALID_PROFILE, ProfileError, clip

ACTIVE_DIR_NAME = "RenderProfiles"
ACTIVE_FILE_NAME = "active_profile.json"
INITIAL = "initial"
UNKNOWN = "unknown"
ENGINE = "unreal"
ENGINES = ("unreal", "unity")
RECORD_KEYS = ("name", "engine", "platform", "values", "values_sha256", "applied_at", "source")
MAX_VALUES = 5000
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def _bad(message: str) -> ProfileError:
    return ProfileError(CODE_INVALID_PROFILE, f"active profile: {clip(message, 120)}")


def active_profile_path(ue: Any) -> Path | None:
    """Return ``<ProjectSaved>/RenderProfiles/active_profile.json`` or None when unknown."""
    try:
        saved = Path(str(ue.Paths.project_saved_dir()))
    except RuntimeError:
        return None
    return saved / ACTIVE_DIR_NAME / ACTIVE_FILE_NAME


def current_platform() -> str:
    """Return a non-empty platform label of at most 60 characters."""
    label = _platform.system() or sys.platform or "unknown"
    return label[:60]


def values_sha256(values: Iterable[Mapping[str, object]]) -> str:
    """SHA-256 (hex) over the values ordered by name; independent of the input order.

    Serialization: UTF-8 of ``json.dumps(ordered, sort_keys=True, separators=(',', ':'),
    ensure_ascii=False)``.
    """
    ordered = sorted(
        ({"name": item["name"], "value": item["value"]} for item in values),
        key=lambda item: str(item["name"]),
    )
    payload = json.dumps(ordered, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def read_values(ue: Any, names: Iterable[str]) -> dict[str, Number]:
    """Read whitelisted CVars back from the engine; unreadable ones are left out."""
    catalog = load_catalog()
    library = ue.SystemLibrary
    found: dict[str, Number] = {}
    for name in names:
        spec = catalog.get(name)
        if spec is None:
            continue
        try:
            if spec.type == "int":
                found[name] = int(library.get_console_variable_int_value(name))
            else:
                found[name] = float(library.get_console_variable_float_value(name))
        except (KeyError, ValueError, RuntimeError):
            continue
    return found


def build_record(
    name: str,
    values: Mapping[str, Number],
    applied_at: str,
    source: str,
    platform: str | None = None,
) -> dict[str, Any]:
    """Build and validate a C2 record; values keep their string form."""
    items = [{"name": key, "value": str(values[key])} for key in sorted(values)]
    record: dict[str, Any] = {
        "name": name,
        "engine": ENGINE,
        "platform": current_platform() if platform is None else platform,
        "values": items,
        "values_sha256": values_sha256(items),
        "applied_at": applied_at,
        "source": source,
    }
    validate_record(record)
    return record


def validate_record(record: object) -> None:
    """Raise ``ProfileError`` unless ``record`` has exactly the C2 shape."""
    if not isinstance(record, dict) or set(record) != set(RECORD_KEYS):
        raise _bad("keys must be exactly " + ", ".join(RECORD_KEYS))
    for key, limit in (("name", 120), ("platform", 60), ("source", 200)):
        text = record[key]
        if not isinstance(text, str) or not 1 <= len(text) <= limit:
            raise _bad(f"{key} must be a string of 1 to {limit} characters")
    if record["engine"] not in ENGINES:
        raise _bad("engine must be unreal or unity")
    values = record["values"]
    if not isinstance(values, list) or len(values) > MAX_VALUES:
        raise _bad(f"values must be a list of at most {MAX_VALUES} items")
    for item in values:
        if not isinstance(item, dict) or set(item) != {"name", "value"}:
            raise _bad("each value needs exactly name and value")
        if not isinstance(item["name"], str) or not item["name"]:
            raise _bad("value name must be a non-empty string")
        if not isinstance(item["value"], (str, int, float, bool)):
            raise _bad("value must be a string, number or boolean")
    digest = record["values_sha256"]
    if not isinstance(digest, str) or not _SHA_RE.match(digest):
        raise _bad("values_sha256 must be 64 lowercase hex characters")
    if digest != values_sha256(values):
        raise _bad("values_sha256 does not match values")
    stamp = record["applied_at"]
    try:
        if not isinstance(stamp, str):
            raise ValueError("not text")
        datetime.fromisoformat(stamp)
    except ValueError:
        raise _bad("applied_at must be an ISO date-time") from None


def write_record(path: Path, record: Mapping[str, Any]) -> None:
    """Validate and write ``record`` atomically; on failure the previous file is untouched."""
    validate_record(dict(record))
    temporary = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(
            json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n"
        )
        os.replace(temporary, path)
    except OSError:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise


def skipped_outcome(name: str, reason: str) -> dict[str, Any]:
    """Response block for a case where no file is written."""
    return {
        "written": False,
        "path": None,
        "name": name,
        "initial": name == INITIAL,
        "values_sha256": None,
        "warning": clip(reason, 200),
    }


def record_active(
    ue: Any,
    name: str,
    names: Iterable[str],
    source: str,
    now: Callable[[], datetime] | None = None,
) -> dict[str, Any]:
    """Read ``names`` back and write the active-profile file; never raises.

    Returns a response block with ``written``, ``path``, ``name``, ``initial``,
    ``values_sha256`` and ``warning``. A failure is reported, never propagated, so applied
    settings stay applied.
    """
    path = active_profile_path(ue)
    if path is None:
        return skipped_outcome(
            name, "active profile file not written: project Saved folder unknown"
        )
    clock = now if now is not None else (lambda: datetime.now(timezone.utc))
    try:
        values = read_values(ue, names)
        stamp = clock().isoformat(timespec="seconds")
        record = build_record(name, values, stamp, source)
        write_record(path, record)
    except ProfileError as exc:
        return skipped_outcome(name, f"active profile file not written: {exc.message}")
    except OSError as exc:
        return skipped_outcome(name, f"active profile file not written: {exc}")
    return {
        "written": True,
        "path": str(path),
        "name": name,
        "initial": name == INITIAL,
        "values_sha256": record["values_sha256"],
        "warning": None,
    }
