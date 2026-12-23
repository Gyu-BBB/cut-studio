# Approved saved J/K/L clock projection (CUT-13)

Start locally with `--approve-shuttle-plan PROJECT REVISION`. The read-only
`inspect_approved_shuttle_plan` takes exactly those scope values and an
explicit whole-frame current position, previous signed speed (0 or ±1/2/4/8),
key j/k/l and a nonnegative elapsed interval up to 300,000 ms. It reports
project end, resulting signed key speed/start frame and projected frame/speed.
It never starts playback, seeks a real browser, examines preferences, renders,
or reads media. The saved clock only supports the integer-frame ordinary
native timeline and rejects matte sources (native program bounds exclude them).
The absolute elapsed interval is an operator/model input, not actual latency.

The native editor uses the extracted pure J/K/L rate, start-boundary and tick
clamping helpers unchanged: same direction doubles to 8x; opposite direction
starts at 1x; K stops; J at frame zero and L at exclusive end stop; J at end
starts at the final included frame. Output frame is the displayed rounded
native clock, not a decoded source address. Native editor still owns live
transport cadence, audio suppression, shortcut focus guards and Space toggling.

Verification:
- 498 deterministic pure native JS vs Python projections across 24/25/30/50/60
  fps with direction, 0/end boundary, tick interval, and fractional-second
  normalized clip-extents.
- Official MCP SDK verified the exact 18-step fixture plus invalid
  approvals/types/path/out-of-range; no media directory, original unchanged.
- Actual isolated Mac Chrome keyboard input matches all 18 SDK start/rate
  and projected frame/rate results at deterministic elapsed times. Test harness
  freezes only page monotonic time, actual app event handling and RAF callbacks
  run normally; no live-clock equivalence is asserted.
- Existing real-time Mac JKL browser regression passes decoded video color
  boundary in reverse, audio guards, speed, opposite direction, K, boundaries,
  Space, frame step, focus/modal/repeat and KR/EN.
