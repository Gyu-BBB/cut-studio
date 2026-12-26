# Isolated custom brush pressure and audio-only AAF clip gain integration

Developer base `554d41d90e039561859beb105b4b08275832bf88`.
Reviewed GFX16 `ed295f8` then `0faa09cb` (delta from `c9f96b8`)
applied as `c3ce2b911ec8ccb9a43d1bf5bd6c5d0eb68224ae` and
`debcfd50ff90baa11526922d9f58a2e193f8d48a`; reviewed AAF feature
`a27f2325449d0c67aabf453ea8659b452e740f3f` (delta from `0fcadc75`)
applied as `cd4470c49cde863c6bcf5b439187b644ad55f821`. All three applied
without conflict. All seven non-shared GFX and nine non-shared AAF
changed blobs are byte-identical to reviewed source. For shared editor,
locale, index and server, the added/deleted source lines in each feature
order match the reviewed deltas exactly, excluding only line-offset and
git metadata changes. Old tracker, route, UI and MCP startup behavior
preserved; the new approved brush geometry field is optional and checked
against the approved stroke, not an actual SDK acceptance.

Custom pressure uses three bounded integer monotonic quarter knots,
piecewise linear response, fixed endpoints and 15% minimum radius;
old preset/eraser/bitmap/spacing/coalesced input behavior unchanged.
Selected saved stroke custom curve is staged separately until explicit
Apply; invalid, pending, stale and discarded drafts cannot mutate it.
Native schema, replay and geometry readback preserve custom-only fields.
Actual physical tablet, browser Canvas and MCP SDK remain unverified.

AAF explicit audio-only constant clip gain scope recognizes supported
AS-01 mono gain graph only with exact opt-in; native metadata/CSV and
independent synthetic graph/author adapter preserve cut timing, source
references and gain, reject unsupported authored loss. Legacy defaults,
existing MCP routes and other interchange behavior retained. No actual
typed pyaaf2 container/host/render compatibility for this new feature.

Focused source-only verification: 33 Python pure tests in 0.486s with
process creation and socket bind/connect disabled. Seven Node unit/mock
cases in 127.899ms, network denied, including fixed local synthetic
brush geometry worker; all 40 passed zero skips. Native brush normalization,
alpha tile coverage, recorded coordinates, explicit saved draft control
transition mocks and old coalesced input; AAF independent authored graph,
writer adapter, exact values and handle CSV, refusal, two-source legacy,
track-gain and authored-loss proofs; static prior route/catalog scopes.
No actual app launch, SDK, browser, FFmpeg, model or full regression.
Specification 209 and all earlier receipts unchanged; no version,
main, release, deployment or push.
