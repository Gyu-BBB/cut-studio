# Position Bézier easing (MOT-07 subset)

Select **Bézier (position)** for the position key leading into the segment. Its two handle heights can be edited in percent. The graph visualizes the two handles, and the position graph directly above shows actual X/Y movement. Time handles are fixed at ⅓ and ⅔ of the segment; heights obey 0 ≤ first ≤ second ≤ 100%, so the motion never extends beyond the two position values. After splitting a clip, its effective partial curve is preserved; the handle diagram shows the underlying curve and editing a height resets that segment's partial interval.

The X/Y interpolation uses the same monotone cubic progress in JavaScript and the FFmpeg filter. Opacity/rotation/scale, two-dimensional free handles, and overshoot are not in scope.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_position_bezier_browser.cjs
```

The Mac browser test edits both handles, reports two visible control points, saves and reloads, and decodes two 15-frame H.264 outputs. With the same endpoint positions, the two edits have middle X of 399.5 and 879.5 px respectively; browser and file agree at the first, middle and final key frames. A separate sample sweep compares both halves of a split curve against the intact curve.
