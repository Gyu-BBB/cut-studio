# Isolated VST3 preset envelope inspection integration

Base `65656e36940051972759dbb811136fc1748cd409`. Reviewed static
metadata-envelope source `4dae658` and exact string-digest validation
correction `16b849c` applied without conflict as `13d0bb1` and `b831faf`.
All seven final feature code/document/test and shared server/index blobs
exactly match the reviewed source. Existing startup, prior preset/host
routes, current dedicated declared-clock MCP and other features remain
unchanged. Only distinct read-only envelope inspection/compare endpoint
and mounted bilingual panel added; selected opaque VST3 v1 preset bytes
are bounded, exact metadata and comparison status only, no state
interpretation, plugin scan/load/apply, output, media or project edits.
No third-party host, runtime or actual generic plugin compatibility.

Focused pure run: 27 Python tests (0.378s) for envelope, prior VST3
snapshot/protocol fixtures, declared-clock MCP and PSB/Premiere scope;
process and socket bind/connect denied. Three Node mounted mocked UI
contract tests (54.744917ms) including exact digest/flags and stale/cancel
refusals. All 30 passed, zero skips. No actual HTTP/browser, SDK, app,
plugin, host, rendering, or full regression. Spec217 exact SHA256
`ba5e67328dde717338eb9a70c5346b326d2243d155f7148a3a4764c9d09feb03`
and previous receipts retained; no deployment, version/main/release or
push. AUD10 remains partial.
