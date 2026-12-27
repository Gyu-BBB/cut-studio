# Combined native group/vignette/marker smoke — failed full acceptance

Exact product cb5349715ba3827a1f7c9f9240ae299ca2db56ff, exact held witness
2595f2d4d56e10c9d97c548d135a6490612e9b49. Owned session 63724 at 01:30 KST
December 28, 2026: EXIT1, fixtureExit1, fixtureFailed, allStagesEntered false,
lastEnteredStage ordinaryRender, stageSequenceValid true, proof null.
HTTP mismatch and guard evidence null; preCleanupStatus null. Owned process
group gone, temporary marker absent and temporary root removed all true.

The entered stage sequence confirms the fixture reached its ordinaryRender
marker after native group create/save/reopen, first one-frame grouped
vignette render and full independent pixel oracle, scoped grouped route
refusals and unchanged refusal inventory, group dissolve/revision save,
explicit native ordinary-copy/reopen, and second one-frame ordinary PNG
render with independent vignette oracle and exact equality against the
grouped decoded bytes. The final proof is absent; these stage markers
are partial evidence only and this invocation did not pass.

The subsequent compound markerRange interval (fixture lines 296–303)
was incomplete. It contains the native marker-plan response assertion,
native range save/reopen and inventory check, a third range render and
blue full-pixel oracle plus output inventory. The failing field or
exception was not observed. Static inspection separately establishes one
fixture mismatch: render_one expects frame_00000000.png unconditionally,
whereas native server -start_number uses sequence.start and png_sequence
packs absolute indices range(job.start, job.end); the intended third
range [1,2) requires frame_00000001.png. This would reject a correct
third output if reached; it does not identify the observed immediate
failure uniquely or prove a product defect.

No third output, marker-range acceptance, final prior/source invariant
or full smoke success claim. No browser/UI undo/host/MCP/AI/full QA claim,
no product correction, retry, guard relaxation or release promotion.
