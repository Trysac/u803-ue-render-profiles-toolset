# Write the C2 active render profile file atomically after apply and revert

Status: accepted (generated, pending human review)

## Context

Other tools need to know which render profile is active and with which engine values. Contract C2 active-render-profile.v1 defines the file shape but not the hash serialization. Settings already applied in the editor must never be undone because a file write fails.

## Decision

A new module active_profile.py builds, validates and atomically writes (temporary file plus os.replace) <ProjectSaved>/RenderProfiles/active_profile.json. The MCP apply and revert functions call it only after a real run without mismatches. Values are the engine read-back in string form; values_sha256 is the SHA-256 of compact, key-sorted, non-ASCII-preserving JSON of the values ordered by name. After a revert the name is the profile of the next snapshot, or initial when the stack is empty. Write failures are reported in the response under active_profile.warning and do not raise.

## Consequences

The file is either the previous one or a complete new one, and it never claims an unverified apply. A revert with mismatches leaves the previous file, which may be stale. Revert records the read-back values of the touched CVars only. The hash serialization is a local choice, not validated against another tool. The schema copy is a placeholder until the maintainer replaces it with the original.
