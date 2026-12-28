# PST-05 exact native title clock — pure witness

Status: passed for three fixed pure tests only.
The bounded held candidate `b78787dfbb85cc91290988295b6b8bb4f69504c6`
tested product source `3134ab3960916f0b2c3452490e9718f1989bbdd3`.
Execution receipt bf79f2: exit 0, child exit 0, named tests passed 3,
named checks passed true, invariant stage and valid sequence.
Owned-resource cleanup checks were successful.

The candidate narrowly admits exact, plain normalized native title
intervals to the PNG/TIFF integer-frame sequence path. Pure boundary
checks exercised five frame rates (24/25/30/50/60 fps), comparing
included frame ordinals against independent half-open interval
expectations. Refusal checks covered unsupported/special title state,
noninteger timing, invalid values, non-sequence and isolated modes,
transitions, adjustment/matte state and incompatible tracks. The static
wiring check confirmed integer trim/timebase/setpts and half-open overlay
gate references in the candidate server source. This did not execute
that rendering path.

The previous native witness failed before render acceptance. This
candidate addresses a concrete independent integer-clock defect found
by inspection; the previous failure's exact cause is still unknown.
Actual PNG/TIFF output, color and transparency, FFmpeg, native editor,
browser, original Adobe MOGRT execution, host compatibility, MCP and
full regression remain unverified. No render-source integration into
the combined branch is claimed by this record. PST-05 remains 75%.
