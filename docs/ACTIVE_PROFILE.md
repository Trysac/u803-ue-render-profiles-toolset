# Active render profile file (contract C2)

After a real `apply_profile` (`dry_run=False`) or `revert_last`, the toolset writes
`<ProjectSaved>/RenderProfiles/active_profile.json` in the shape of
`schemas/c2-active-render-profile.v1.schema.json`.

- `values` are the values read back from the engine, in their string form, ordered by name.
- `values_sha256` is the SHA-256 of the UTF-8 of
  `json.dumps(values, sort_keys=True, separators=(',', ':'), ensure_ascii=False)` over the values
  ordered by name. This serialization is this project's choice; it is not validated against another tool.
- The file is written to a temporary file and moved with `os.replace`, so a failure leaves the previous file intact.
- Dry runs, failed applies and applies with mismatched read-backs write nothing.
- A revert to the initial state writes the name `initial` and the response says so.
- A write failure is reported under `active_profile.warning` and never undoes applied settings.
