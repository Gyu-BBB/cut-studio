# XCH-10 vector mask PSD export: compact guarded synthetic witness

Status: PASS for exactly four bounded tests, 2026-12-29 11:30 KST.
Product 4d55c20a5374a39686a34c8769b0cb852c61918b, held
8cce89720460565f4710f716dc988a2f600640c9.
Chunk 4ba952, EXIT 0, childExit 0, namedTestsPassed 4,
namedChecksPassed true, stageSequenceValid true, last stage invariant,
compactSyntheticDescriptorCaptureVerified true, stderr empty list;
ownedGroupGone, ownedTempMarkerAbsent and ownedTempRemoved true.

Three memory-only tests verify independent wire records and existing
exact import, graph/hidden sample and exact PNG refusals. One compact
actual descriptor read/capture case uses a synthetic 1280×720 untagged
RGBA8 PNG with two visible colors and zero outside quarter rectangle
[320,180,960,540]. Saved graph, metadata and PNG each fit 8 KiB;
mock validator verifies exact isolated metadata, stale submitted graph
refuses, preview/confirm yields one PSD v1 layer with exact editable
rectangle and all RGBA planes, source/saved/metadata bytes and inventory
unchanged, save lock released. No actual native validator/HTTP API,
save/reopen, render, hostile filesystem, mid-capture replacement,
higher-entropy on-disk fixture, user media, browser, MCP or Photoshop
host proof. No full regression, installation or rights proof.

Product correction delta full-index binary SHA-256
efcee84c8619bd454b2ff57de193e5d3b9ed4f6a216b5ea2cdddef9af1e7812c.
Development and canonical branches receive evidence only; no source
integration or held wrapper/compact harness adoption. XCH-10 remains
partial; no stable release or core/spec status promotion claimed.
