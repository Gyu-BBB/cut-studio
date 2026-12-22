# Exact ordinary still boundaries

Ordinary unadjusted image clips in the opaque, non-transition timeline
use the existing program-frame overlay boundary gate. The still
input is trimmed by frame count, placed in a 1/FPS timebase, and
offset by its integer timeline frame. This avoids rounding 2/30
seconds upward in the visibility gate or 10/30 downward in PTS and
losing the first or last frame.

Video, text, isolated rendering, alpha/PNG sequence, transition,
mask/effect and routed-adjustment timing policies are unchanged.
This is a separate renderer fix, not nested editable playback.

Mac Chrome test: `node qa/test_still_frame_boundary_browser.cjs`
uploads generated PNGs via the native app, asks the regular renderer
for H.264, and checks all 12 frames at 30 and 25 fps, including the
first and final frames of disjoint stills and the true black gap.
