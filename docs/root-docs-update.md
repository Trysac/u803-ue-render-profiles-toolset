# Replacement text for root documents

The maintainer copies this text into `README.md`, `llms.txt` and `AGENTS.md`, which this change could not edit.

## README.md (section Status)

Not tested inside Unreal yet. `tests/ue_smoke.py` is the in-editor smoke test. Its first step, `registry`,
checks that `AssetIntakeToolset`, `CaptureToolset`, `RenderProfilesToolset` and `PerfProbeToolset` are registered
in the Toolset Registry and that `RenderProfilesToolset` has `list_profiles`, `describe_profile`,
`snapshot_current`, `diff_profiles`, `apply_profile`, `revert_last` and `export_scalability_ini`. It also saves
`Saved/Smoke/evidence-<repo>-<date>.json`; once a person copies such a file into `evidence/`, this section must state
its engine version, its date and what was not tested.

## llms.txt (line to add)

- Engine status: Not tested inside Unreal yet; see docs/evidence.md.

## AGENTS.md (row for the folder map)

| `evidence/` | Smoke evidence JSON copied by a person from `Saved/Smoke/` after an editor run. Never create or edit by hand. |
