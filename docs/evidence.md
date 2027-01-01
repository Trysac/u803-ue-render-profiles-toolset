# Engine evidence

Not tested inside Unreal yet.

`tests/ue_smoke.py` runs inside Unreal Editor and writes `Saved/Smoke/evidence-<repo>-<date>.json`
with `repo`, `commit`, `engine`, `date`, `passed`, `total` and `steps`. Local paths are removed from it.
The first step, `registry`, checks that `AssetIntakeToolset`, `CaptureToolset`, `RenderProfilesToolset`
and `PerfProbeToolset` are registered together and that `RenderProfilesToolset` exposes its seven functions.

Only the script writes evidence, and only inside the editor. A person copies the file into `evidence/`
after a run with the four plugins installed in one test project. Until then the `evidence/` folder stays
empty and the docs make no claim about an engine run. `tests/test_docs_match_evidence.py` enforces this.
