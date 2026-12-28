# XCH-04 declared multitrack native draft (limited, source-only)

New separate Korean/English exchange action for the explicitly supported
synthetic revision 38/45 graph with 2–4 populated picture tracks, at most 64
hard cuts total and eight source associations. Same-track overlap, empty or
noncontiguous tracks, duplicate items, unknown metadata/effects, audio,
transitions, ambiguous sources or non-unit speeds refused. Cross-track overlap
is preserved. Operator explicitly declares ordinal V1 below V2 (bottom-first),
source start ticks, source mappings and canvas. No claim about host-authored
Premiere layer stack or visual compatibility. No original paths opened.

New v2 multitrack native and plan profiles and separate endpoint prefix use
the existing captured-source/clock verification, consent digest and unsaved
native draft. V1 default endpoints and MCP plan profile do not admit v2.
New draft includes ordered native visual tracks V1–V4 and exact per-track
cut positions/source offsets. UI displays cut track ordinal, verifies ordered
native track IDs and cut association before dirty-guard opening, no project
write. User must explicitly save. Actual Photoshop/Premiere host and media
association remain unverified.

Prepared Python synthetic timing/registry/probe-double and Node event fixtures
check cross-track overlap, same-track and schema refusals, explicit order,
exact source mapping and digest, wrong project stack/confirm refusal and no
source registry mutation. Tests not executed. Actual native HTTP media, render,
browser, host, generic MCP and full XCH-04 acceptance remain open.
