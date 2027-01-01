# Active render profile file (contract C2)

After a real `apply_profile` (`dry_run=False`) or `revert_last`, the toolset writes
`<ProjectSaved>/RenderProfiles/active_profile.json` in the shape of
`schemas/c2-active-render-profile.v1.schema.json`, an exact copy of the shared contract (SHA-256
`8b00fdd82eea7779eea23f6070f87bacb40a10f3be597dfbbdb044ebf915f14e`, checked by a test).

- `values` are the values read back from the engine, in their string form, ordered by name.
- `values_sha256` is the SHA-256 of the UTF-8 of
  `json.dumps(values, sort_keys=True, separators=(',', ':'), ensure_ascii=False)` over the values
  ordered by name. This serialization is this project's choice; it is not validated against another tool.
- The file is written to a temporary file and moved with `os.replace`, so a failure leaves the previous file intact.
- Dry runs, failed applies and applies with mismatched read-backs write nothing, so the file can still
  name the previous profile; readers must compare `values` with the engine before trusting `name`.
- A revert writes the profile of the previous snapshot only if the engine holds that profile's values. Otherwise
  the name is `unknown`: snapshots survive an editor restart, console variables do not.
- A revert to the initial state writes the name `initial` and the response says so.
- A write failure is reported under `active_profile.warning` and never undoes applied settings.
