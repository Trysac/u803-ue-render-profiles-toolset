# Compare each function with the official Unreal toolsets

Status: proposed (nothing is removed until the maintainer approves it)

## Context

Unreal Engine 5.8 ships its own toolsets for the experimental MCP server. A function that repeats an official one costs maintenance and confuses an agent that sees both. On 2027-01-02 the Toolset Registry of Unreal Editor `5.8.4-58902052+++UE5+Release-5.8` on Windows was read with `unreal.ToolsetRegistry.get_all_toolset_json_schemas()`: 61 toolsets and 899 functions, this one included. The comparison reads names, descriptions and parameters. The official functions were not run.

## Decision

Proposal: keep the seven functions.

| Function | Official equivalent in 5.8.4 | Proposal | Reason |
|---|---|---|---|
| `list_profiles` | none | keep | No official render profiles. |
| `describe_profile` | none | keep | No official render profiles. |
| `snapshot_current` | partly `EditorAppToolset.SearchCVars` | keep | The official function finds console variables by one name per call. This one reads the whole catalog and saves it for the revert. |
| `diff_profiles` | none | keep | No official comparison. |
| `apply_profile` | none | keep | No official function of the 899 is described as setting a console variable. |
| `revert_last` | none | keep | No official revert. |
| `export_scalability_ini` | none | keep | `ConfigSettingsToolset` edits sections of the project settings, not scalability levels. |

Use `SearchCVars` to look up one variable that is not in the catalog.

## Consequences

The toolset stays as it is for now. The comparison must be repeated when the engine version changes, because the official toolsets are experimental.
