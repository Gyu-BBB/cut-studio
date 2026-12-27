# Corrected combined native smoke — failed full acceptance

Exact product cb5349715ba3827a1f7c9f9240ae299ca2db56ff, exact held witness
87042440c72e1b69bf085639bea1600cac13017e. Owned session 7236 at 02:00 KST
December 28, 2026: EXIT1, fixtureExit1, fixtureFailed, allStagesEntered false,
lastEnteredStage markerThirdDecoded, stageSequenceValid true, proof null.
HTTP mismatch, guard evidence and preCleanupStatus null. Owned group gone,
temporary marker absent and owned temporary root removed all true.

The marker sequence now reached markerPlanExact, markerSaveExact and
markerThirdDecoded after the previous ordinaryRender marker. Those stage
markers follow exact native marker plan [1,2), ordinary range save/reopen
and exact inventory delta, successful third PNG range task, correct
absolute frame_00000001.png ZIP member and bounded decoded RGBA shape.
Earlier group/ordinary vignette one-frame independent oracle and exact
decoded equality, group save/reopen/dissolve/copy and scoped refusals
were again reached. The final proof remains absent.

The next assertion is the independent blue full-frame RGB/alpha oracle
(line 303), followed by output inventory assertion (line 304). The next
marker markerRange was not entered. No raw pixel measurements, inventory
delta, or exact failing assertion/exception were observed. No third
blue pixel accuracy, final source/prior invariant or full smoke acceptance.

Separate source inspection: the ordinary still alpha-sequence branch
excludes sequence/transparent from plain_bounds, thereby using
six-decimal seconds for trim and PTS offset rather than the existing
integer frame branch. With image2 -framerate 30, one-frame placement at
1/30 becomes 0.033333 / (1/30) = 0.99999 ticks. This is a concrete
fractional-clock precision defect in source construction; whether it
caused this actual failure is not established. No product correction,
runtime retry, guard relaxation, browser/host/MCP/AI/full QA or release
promotion in this receipt. The earlier index mismatch receipt remains
unchanged.
