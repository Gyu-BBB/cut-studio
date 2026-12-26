# Isolated elementary MLT native profiles and PSD opacity integration

Based on exact developer-only `28d854725bdeaadfc09bb4feffc4aa6f9d053b19`,
adopted the separate reviewed PSD opacity profile `a548e2a` (delta from
`d9d50ac`) as `15b8875`, followed by native MLT v2 profile `1c75014`
(delta from `f09bd25`) as `606c928`. Only a documentation append
conflict required resolution, retaining the entire previous actual
MLT v1 receipt and separately scoped v2 description. No product conflict,
version, main, release, deployment or specification 206 change.

PSD opacity introduces separately selected exact layer opacity bytes
with a fixed opaque base, binary pixel alpha, explicit digest approval and
deterministic cached preview. All-255 UI requests still use the old profile,
route, record/digest/report, filename and byte-identical writer. The
new profile is not the previously actual-tested external SDK stack
profile; external SDK forced recomposition, Photoshop host, rendering
and general color/opacity compatibility are not proven.

MLT v2 explicitly selects native integer size/rate combinations and
exact square-pixel reduced display aspect ratios, with strict source
clock/field/SAR declarations. The old v1 grammar, output attributes,
MCP declaration-only tool and prior exact actual native HTTP v1 receipt
remain scoped to v1. No actual native v2 HTTP/media/4K/60fps/host/browser
or render proof. The same native routes accept the explicit profile,
and UI verifies the response profile before using it. No new static
asset allowlist entries were necessary.

Focused pure verification: 38 Python tests (0.592s, subprocess and
socket bind/connect denied) and five Node test cases (51.778ms,
network denied), all passed, zero skipped. Includes old native MLT
import/export, old MCP declaration tool exact result and refusal of
v2-only input, 45 independent v2 size/rate combinations, strict profile
and clock refusals, exact imported module pins, both PSD byte-level
stack profiles and independent rational compositing oracle, old PSD
pair and MCP, existing catalog/route/static guards, and mocked explicit
v2 export action including mismatched response and mutual busy controls.
The prior integrated source test was updated only to the new exact
approved stack UI hash, adding explicit old writer and new codec pins.

These tests do not constitute actual combined integration, runtime SDK,
host, media, render, browser, or all-feature acceptance. Scope/status
counts remain unchanged; previous evidence and specification 206
remain byte-identical where applicable.
