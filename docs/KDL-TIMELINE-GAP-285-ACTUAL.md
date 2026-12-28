# KDL-CUT-08 explicit timeline space — actual pure contract witness

Status: passed. The bounded macOS Node witness used held candidate
`ddb7bf124f3f43220e5cc2f8a265799500557a4a` on product source
`1ac90cab18d70ae2c6dee78b78e6361ea5505a85`.
Execution receipt eeafd7: one fixed suite, exit 0, child exit 0,
namedChecksPassed true, guardEvidence null. Owned process group,
temporary marker and temporary directory cleanup were verified.

The pure fixture covers five frame rates (24/25/30/50/60), explicit
checked visual/audio lanes, exact right/left shifts of clip spans,
unchanged durations/source offsets, inverse restoration and untouched
clip identity in unselected lanes. It rejects occupied/crossing ranges,
timeline overflow, overlapping selected lanes, locked tracks, special
or linked projects, unknown modes and fractional range boundaries.
Legacy Extract remains callable. Static checks cover operation selection,
preview invalidation and recomputed-plan equality, project snapshot
revalidation and the existing editor mount/mutation route.

No actual editor boot, browser select/preview/confirm/undo, native
save/reopen, media, FFmpeg, render, MCP or full regression was executed.
The scoped ordinary checked-track feature does not establish automatic
all-gap detection, linked/special editing, full Kdenlive parity or a
complete KDL-CUT-08 acceptance. No original core score promotion.
Combined integration behavior remains a separate verification.
