# KUX11 ordinary timeline anchored zoom and fit

Source-only implementation on exact eb339e1. Existing timeline range control
still exposes actual pixels/second (default 72; max 200) for existing UI/QA
consumers. Lower limit extended to 0.05, centi-scale precision, explicit
KR/EN +/- and whole/primary-clip fit buttons. Range slider and +/- zoom
about the playhead without seeking; offscreen playhead is brought toward
viewport center, bounded by content edges. Alt+wheel only on timeline lane
content, pointer-anchored, coalesced per animation frame. Other wheel
modifiers/unmodified scroll remain unchanged; pointer zoom also leaves focused
text/editable inputs alone. Keyboard step keys attached
only to the focused range input, no global shortcut or IME handling; no zoom
during clip drag, ruler scrub or modal. Status/ARIA gives actual scale and
tool hints; selection button disabled without selected primary clip.

Overview safety: below one CSS pixel per sequence frame, clips are exact
subpixel-width visual spans (no artificially enlarged minimum widths), never
interactive/focusable clip hitboxes; marker symbols are noninteractive visual
lines. Track/ruler seeks remain available, with selection preserved on
overview lane seeks. Direct timeline asset drop and clip move/trim are blocked.
At detail scale, a clip must be at least 24 CSS pixels wide to leave distinct
native 7px trim handles and a body. Narrow detail clips have true width,
no pointer or trim hitboxes, and retain deliberate tab/Enter selection using
stable identity. Existing precise inspector/keyboard commands still operate
on consciously selected native clips; zoom alone never changes selection.
Visible KR/EN mode indicator and aria-live announcement distinguish overview,
short-clip keyboard state and detail. Subpixel visuals may not be physically
visible at extreme fit; no false clickable area is drawn.

All viewport math is deterministic and separate from project time,
clip geometry, markers, selection, undo/dirty/revision, storage and media
files. Existing timeline renderer reused with bounded adaptive ruler density
and maximum 1805-second display extent (1800-second ordinary edit cap plus
tail); optional transient visible-right anchor ensures blank timeline
viewport can remain anchored where possible. Fit project includes all
ordinary clip instances, markers and export-range endpoints. Fit selection
means existing single primary selected clip, not uncommitted batch dialog
selections; empty project fits default 20 seconds. No fractional workbench,
nested editor, native pinch gesture or global OS shortcut claim.

Logical frame anchor calculated in continuous coordinates; actual scroll
rounding and physical viewport edges/low magnification may prevent exact
one-frame visual anchoring. At a ten-minute fit there may be many video
frames per pixel; no unconditional <=1-frame visual browser guarantee.
Separate actual evidence needed: fixed 600s timeline, viewport and DPR,
20 alternating zoom actions at resolvable scale, exact playhead/clip data
unchanged, measured physical anchor error, clamps explicitly reported,
fit project and selected interval, wheel/keyboard/IME/modal/drag behavior,
KR/EN controls and long timeline performance. Pure deterministic tests
prepared but held, not run; JS syntax/source checks only. No browser,
native, MCP, full accessibility or whole KUX11 parity claim.
