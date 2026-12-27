# KDL-CUT09 Match Frame corrected native witness — failed, no acceptance

Exact held witness 498996a5321125bf24dec9f539e91867a7cfdee5, underlying
product ba974eeac25814960aaa800f349c7c3a72f64fcf.
Owned session 42219 (00:00 KST December 28, 2026): EXIT1, fixtureExit1,
fixtureFailed, allStagesEntered false, lastEnteredStage sourceStreamIdentity,
stageSequenceValid true; HTTP mismatch, guard evidence and proof null.
Owned group gone, temporary marker absent and owned temporary root removed
all true.

Static interpretation of the exact fixture lines 140–148: the entered
sourceStreamIdentity marker follows successful source authoring, bounded
probe receipt and the stream identity assertion for a single video stream,
H.264, 320x180, 24 frames, average and nominal rates 30/1. The next marker
sourceStreamColor was not entered; the intervening assertion checks SAR,
field order, pixel format, range, matrix, transfer and primaries together.
No individual failure field or exception was observed. These stage
markers are partial diagnostic evidence only, not acceptance or a
verified source packet clock.

No packet geometry/clock, owned source read, native registration,
planner, saved graph, refusal cases or accepted output was established.
No browser/rVFC, MCP, external host or full QA claim. The prior failed
30b129b witness receipt remains unchanged; this distinct corrected
invocation did not pass. No product adoption, retry or guard relaxation.
