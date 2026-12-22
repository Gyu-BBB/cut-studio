### PRJ-07: native project-open effect recovery diagnostics

`--scope-project-effect-review PROJECT REVISION` enables the read-only
`inspect_project_effect_recovery` diagnostic only for that exact pair.
It uses the same pure effect registry and finding classifier as native
project-open review, but returns only typed aggregate counts. Counts cover
malformed entries and stack structure, unsupported effect types, and
unavailable plugin references. No effect, filename, project content, path,
plugin name or clip identity is returned.

This is not complete recovery or resource availability. No fonts, LUT
files, media registry, media bytes, remote services or native plugins are
opened. Native UI may include its separate resource findings and may limit
its combined issue list; this diagnostic scopes to the effect findings
and refuses if 2,048 effect rows or 500 findings would be exceeded.

Official MCP checks exact scope, stale revision, read-only capabilities,
redaction and fail-closed caps. Isolated Mac Chrome compares an actual
native open recovery dialog on an owned synthetic project against the
MCP counts: 5 matching effect findings over 2 clips, with the original
saved bytes unchanged.
