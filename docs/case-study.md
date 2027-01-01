# Case study: u803-ue-render-profiles-toolset

Status: figures marked `PROVISIONAL (no id)` until `figures.json` (E1) assigns an `id`.

## 1. Problem and baseline

Tuning rendering for a target GPU means typing console variables by hand, with no record, no safe revert and no link to the Low/Medium/High presets (README, Problem).

Baseline: Epic's documentation states that Unreal MCP "is Experimental" and runs tool calls one at a time on the game thread (S1), so each step an agent repeats by hand is serial editor work. No manual time baseline was measured for this repo.

## 2. Success measure (defined before building)

Toolset for: versioned render profiles (CVars, scalability): resolve, validate, diff, apply and revert plans. Measure: a profile resolves deterministically; a diff between two profiles is exact; every apply plan has a revert plan; CVars missing in the engine are reported. Factory run budget and scope are in `docs/PROJECT.md` (Objective, Scope, dated 2026-11-08).

## 3. First deliverable and why

Profile resolution and apply/revert plans as pure core: reversibility is checkable by test without a GPU. The packaged profiles are labelled "example, validate on your hardware".

## 4. Measured result

| Figure | Value | Where measured | id |
|---|---|---|---|
| Tests passing | 140 | test suite run in this repo, 2026-12-13, Windows, Python via uv (`docs/TESTING.md`) | PROVISIONAL (no id) |
| Factory API cost | USD 1.0220 | `docs/PROJECT.md` "Factory run" table, Anthropic list prices | PROVISIONAL (no id) |

All four toolsets (u801-u804) together: USD 4.52, 4 of 4 merged (factory STATE B10). Per-repo costs sum to 4.5226.

## 5. How to verify

```
git clone https://github.com/Trysac/u803-ue-render-profiles-toolset
cd u803-ue-render-profiles-toolset
uv run python scripts/check.py
```

`scripts/check.py` runs every gate, tests included (`docs/TESTING.md`). Public repository (MIT). Install steps for the Unreal plugin are in `README.md`. No video or editor demo yet.

## 6. Known limits

- Tested inside Unreal Editor `5.8.4-58902052+++UE5+Release-5.8` on Windows on 2027-01-01, with the four toolsets of this family installed together: 13/13 smoke steps passed (`evidence/evidence-2027-01-01.json`). Not tested: other engine versions, packaged builds, other operating systems, and `stat gpu` timings of `lumen-lite-6gb`. CI itself runs against a fake `unreal` module.
- Unreal MCP is documented by Epic as experimental; APIs and data formats may change (S1). The toolset targets UE 5.8; the page read on 2026-12-13 is the 5.9 documentation (S1 note).
- Plugin packaging for distribution needs Miguel (factory STATE B10).
- No manual-build baseline was measured; there is no claim of being faster than a person.
- Cost is the factory's recorded API spend at list prices, not total effort (human hours: pending measurement).
- Editor and packaged-game scalability differ (README); the `stat gpu` check of `lumen-lite-6gb` is pending.

## 7. Short version (CV / LinkedIn)

Built an MCP toolset for Unreal Engine 5.8: versioned render profiles (CVars, scalability): resolve, validate, diff, apply and revert plans. Pure tested core plus a thin adapter over the `unreal` module; 140 tests, USD 1.0220 of factory API spend (provisional figures, no id yet). Smoke run in Unreal Editor 5.8.4 on 2027-01-01: 13/13 steps.
