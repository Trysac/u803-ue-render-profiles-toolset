# Smoke test confirms the Toolset Registry first and saves path-free evidence

Status: accepted (generated, pending human review)

## Context

The in-editor smoke test called the toolset module directly, so a toolset that was not registered with the Toolset Registry could go unnoticed. Docs could also claim an engine run that no saved file proved.

## Decision

The smoke script starts with a 'registry' step that reads unreal.ToolsetRegistry.get_all_toolset_json_schemas(), matches names by their last dot-separated segment, and requires the four toolsets and the seven RenderProfilesToolset functions. Later steps still run after a failure. It also writes a sanitized evidence-<repo>-<date>.json with repo, commit, engine, date, passed, total and steps. A test ties the docs to the files in evidence/, and only the script creates those files.

## Consequences

A missing toolset or function is visible in the first step, named in its error. Evidence is comparable across machines because paths are removed. Docs cannot claim an engine run without evidence. A person still has to do the engine run and copy the file into evidence/.
