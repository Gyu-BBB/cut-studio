# UI-01 static native four-panel topology
`--enable-workspace-topology` exposes `inspect_native_workspace_topology`
with the same explicit integer viewport/deck/workspace geometry and
built-in/custom preference shape as the native workspace planner, plus
Korean/English. It reads only fixed application HTML and CSS, uses the
existing native layout and locale helpers, and returns four panel
landmark roles and heading IDs/labels, DOM order, visual grid rows and
whether each resize separator is rendered. No project, media, browser
state, active preference reading or changes. Rendered means part of
the layout, not guaranteed inside the visible screen: narrow panels
can scroll and intermediate viewports can have an overflowing grid.
Single workspace is the actual native one-window composition, not
a claim of multi-window support. Source archive closure includes the
static CSS and existing adapters.

Actual isolated Mac Chrome matched SDK exactly in seven cases:
default editing, flipped color, audio, custom, compact graphics,
narrow mobile and short graphics. Read actual DOM order, bounding
rectangle row ordering and AX tree role/name for all four panels,
plus visible splitter flags. Official SDK strict failures and static
catalog/schema passed, source files/settings unchanged by tool.
