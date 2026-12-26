# Isolated ordinary PSB bottom-first profile integration

Developer base `0fcadc75f01ed220075bb6e8e343390c9ada6cb2`; exact approved
feature `18339d814176eb7faa21563160959ca8ec549522` (delta from `86ac971`)
applied without conflict as `e40ce230a09e99145f6bb52ac75b234243641395`.
All nine non-shared changed files match that feature commit exactly; the
shared server delta contains only the explicit bottom-first import/export
routes, passing `bottom_first=True` to the existing scoped codec.

Top-first ordinary PSB still exists on its original routes and digest
header; both order candidates use explicit separate consent and reject
cross-profile approval headers, never infer an input's order. Prior ordinary
PSD, sparse/nested PSB, PSD opacity, MLT v2 and MCP scope pins remain intact.
The prior failed external SDK receipt remains byte-identical, not relabeled.
The new profile is experimental until an independent actual SDK oracle runs.

Focused source-only regressions: 32 Python tests in 0.482s, process spawning
and socket bind/connect disabled; 12 Node mocked UI tests in 70.851ms,
network denied. All 44 passed, zero skipped. New independently authored
wire fixture, both physical-order refusals, exact canonical RAW/source
geometry, distinct preview/approval, stale source and unsupported inputs;
old ordinary top-first PSB and PSD, nested PSB, MLT v1 MCP/v2 native scope,
PSD opacity; actual UI callbacks mocked for distinct import/export routes,
legacy PSD/nested/sparse headers, KR/EN, cancel/stale/error and hidden refusal.
This is not actual native HTTP, browser, SDK, Photoshop, render, full
MCP or full regression evidence. Specification 208 stays byte-identical;
no app deployment, release version, main or publication change.
