# KDL-GFX03 plain WebVTT / SBV export — fixed pure witness

Status: passed for the bounded pure Node fixture only.
Held candidate `a238b514472ff28b65ea9f212977dbdf63f78c4c`
tested corrected product `2af91981888e8a363ee4fcbec574a28599bd0fc0`.
Execution receipt 032d11: exit 0, child exit 0, one named test,
named checks true and owned-resource cleanup verified.

The fixed fixture compared exact VTT and SBV time/text output at
24/25/30/50/60 integer fps, including multilingual cues, one-frame
intervals and the 30-minute boundary. Strict parser roundtrip matched
the expected cues. Off-grid, overlapping, malformed, styled, muted
and unknown fields refused; VTT raw ampersands refused while SBV plain
non-entity ampersands roundtripped. The source object and existing
SRT output were unchanged. Static UI string/wiring checks included
the distinct Korean/English VTT and SBV actions and error path.

This is pure serialization, refusal, and static UI evidence, not
actual editor/browser interaction, download, save/reopen, rendering,
styled caption or ASS support, MCP, external host or full QA.
The corrected source delta can be integrated where the import
preimages are identical; this is not an integrated runtime result.
KDL-GFX03 remains scoped and separate from the original core 188.
