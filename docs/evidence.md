# Engine evidence

Tested inside Unreal Editor 5.8.4 on 2027-01-01: 13/13 steps (`evidence/evidence-2027-01-01.json`).

`tests/ue_smoke.py` runs inside Unreal Editor and writes `Saved/Smoke/evidence-<repo>-<date>.json`
with `repo`, `commit`, `engine`, `date`, `passed`, `total` and `steps`. Local paths are removed from it.
The first step, `registry`, checks that `AssetIntakeTools`, `CaptureTools`, `RenderProfileTools`
and `PerfProbeTools` are registered together and that `RenderProfileTools` exposes its seven functions.

Only the script writes evidence, and only inside the editor. A person copies the file into `evidence/`
after a run with the four plugins installed in one test project. Every claim
about an engine run must match the newest file there; `tests/test_docs_match_evidence.py` enforces this.
