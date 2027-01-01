"""The docs may claim an engine run only when a saved evidence file proves it."""

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MARKER = "Not tested inside Unreal yet"
NOT_TESTED = re.compile(r"(?i)not tested[^.\n]*")
CLAIM = re.compile(r"(?i)\b(tested|verified)\b[^.\n]{0,40}\b(unreal|engine|ue ?5)")
FORBIDDEN = re.compile(
    r"(?i)(tested successfully|successfully tested|all green|all steps passed|verified in unreal)"
)


def check_docs(evidence: list[dict[str, Any]], docs: str, update: str) -> list[str]:
    """Return the list of problems between docs and evidence (empty when consistent)."""
    problems: list[str] = []
    if not evidence:
        if MARKER not in docs and CLAIM.search(NOT_TESTED.sub("", docs)):
            problems.append("engine claim without evidence")
        return problems
    for ev in evidence:
        steps = ev.get("steps", [])
        green = (
            bool(steps)
            and steps[0].get("step") == "registry"
            and all(s.get("ok") is True for s in steps)
            and ev.get("passed") == ev.get("total") == len(steps)
        )
        if green:
            for key in ("engine", "date"):
                if str(ev.get(key)) not in update:
                    problems.append(f"update text lacks {key}")
            if "not tested" not in update.lower():
                problems.append("update text lacks what was not tested")
        elif FORBIDDEN.search(docs):
            problems.append("success claim despite failed step")
    return problems


def green_evidence() -> dict[str, Any]:
    return {
        "engine": "5.8.4",
        "date": "2026-01-05",
        "passed": 2,
        "total": 2,
        "steps": [{"step": "registry", "ok": True}, {"step": "x", "ok": True}],
    }


def failed_evidence() -> dict[str, Any]:
    ev = green_evidence()
    ev["steps"][1]["ok"] = False
    ev["passed"] = 1
    return ev


def test_repository_docs_match_evidence() -> None:
    evidence = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((ROOT / "evidence").glob("*.json"))
    ]
    docs = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "docs").rglob("*.md")))
    update_path = ROOT / "docs" / "root-docs-update.md"
    update = update_path.read_text(encoding="utf-8") if update_path.exists() else ""
    assert check_docs(evidence, docs, update) == []


def test_acceptance_files_exist() -> None:
    assert (ROOT / "tests/test_registry_step.py").is_file()
    assert (ROOT / "tests/test_docs_match_evidence.py").is_file()
    assert (ROOT / "uv.lock").is_file()
    assert (ROOT / "evidence/").parent == ROOT


def test_no_evidence_with_marker_passes() -> None:
    assert check_docs([], f"{MARKER}. Tested in Unreal 5.8.", "") == []


def test_no_evidence_without_claim_passes() -> None:
    assert check_docs([], "Plain docs. Not tested in the engine.", "") == []


def test_no_evidence_with_claim_fails() -> None:
    assert check_docs([], "The toolset was tested in Unreal 5.8.", "")


def test_green_evidence_requires_engine_date_and_gaps() -> None:
    good = "Engine 5.8.4 on 2026-01-05. Not tested: packaged builds."
    assert check_docs([green_evidence()], "", good) == []
    assert len(check_docs([green_evidence()], "", "")) == 3


def test_failed_evidence_rejects_success_claim() -> None:
    assert check_docs([failed_evidence()], "The toolset was tested successfully.", "")
    assert check_docs([failed_evidence()], "Registry step failed in the last run.", "") == []


def test_empty_steps_is_not_green() -> None:
    ev = {"engine": "5", "date": "d", "passed": 0, "total": 0, "steps": []}
    assert check_docs([ev], "all green", "")


def test_registry_must_be_the_first_step() -> None:
    ev = green_evidence()
    ev["steps"].reverse()
    assert check_docs([ev], "The toolset was tested successfully.", "")
