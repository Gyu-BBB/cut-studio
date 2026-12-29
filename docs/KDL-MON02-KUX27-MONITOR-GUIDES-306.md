# Program monitor display guides (candidate, not executed)

Independent accessible KR/EN toggles, both off on page load. Safe-area
overlay uses action inset 5% and title inset 10%; 3×3 grid uses thirds.
The inert SVG sibling overlays the actual viewer canvas bounding rectangle,
not the padded monitor stage or letterbox bars. It scales with the canvas
and stage through ResizeObserver and window resize; unsupported ResizeObserver
disables toggles rather than displaying stale guides. No project state,
render graph, canvas drawing, export, source modification, network request,
MCP or storage mutation. The only server change is the exact static asset
allowlist name. Toggle state is session-local (not persisted).
The current centered canvas has no border, padding or transform; this
geometry is for that layout, not arbitrary CSS transforms or object-fit
inside a canvas element.

Prepared pure Node geometry and mocked DOM resize/toggle/locale tests, plus
static HTML/CSS/allowlist assertions. Real browser layout, keyboard/focus,
visual visibility and renderer/export isolation are not yet verified in a
browser. No complete MON02/KUX27 acceptance claimed.
