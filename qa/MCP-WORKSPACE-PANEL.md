# UI-04 native workspace preset splitter preview
`--enable-workspace-resize` exposes `inspect_native_workspace_resize`.
Declare integer CSS pixel viewport width/height and actual deck client
width/workspace client height, one freshly selected built-in numerical
preset (color, audio, graphics), target splitter and signed pointer delta
(horizontal for media or properties, vertical for timeline). Returns
visible state, flipped layout, movement direction, and exact native
before/after splitter ARIA ranges and values for the three panels.
Hidden rows are null. Does not read or write any local settings, browser,
project, file, media, or execute a resize. The actual native panel-sizing
module and fixed local Node adapter share geometry, clamp and direction.
Default edit/custom layouts are not covered (CSS-based default or saved
user preferences, neither is consulted); no chained drags, fractional
viewport or browser zoom inference.

Verified via official local SDK opt-in, strict negative cases, unchanged
synthetic private sentinel and capability schema. Actual isolated Mac
Chrome splitters matched projected size/range on 5 independent pointer
movements including flipped media/properties, minimum and maximum clamps,
timeline direction, plus hidden compact/short geometry. Native existing
browser regression passed: pointer/keyboard, limits, bilingual labels,
persistence, compact/short fallback and restoration of default layout.
