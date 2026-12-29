# KDL-CUT09: source In match on the sequence clock

Narrow source-to-timeline navigation for native ordinary v1 projects only.
Select a source monitor's exact In frame, then select an occurrence in the
new position list (one unique occurrence is preselected). Jump closes the
source monitor, selects the corresponding timeline clip and seeks the exact
sequence tick, using the existing low-zoom focus fallback.

The planner derives only 1× forward ordinary audio/video ranges from the
existing direct asset graph and maps the half-open source window by
`timelineStart + sourceInMark - clipSourceIn`. Retimed, reverse, frozen,
curve, linked/detached audio, transition/crossfade and special track
occurrences are excluded; malformed projects, v3 and grouped/nested
projects are refused. All candidate positions are revalidated against the
current project, revision, source session and exact mark before navigation.
No project, source, timeline edit, API, media read or export is performed.

The guarded pure fixture checks half-open arithmetic across 24/25/30/50/60
fps, ambiguity, stale plans, unsupported cases and static UI wiring.
This is NOT RUN until independently verified. It is a source In coordinate
match, not actual decoded-frame detection, playback proof, reverse
timeline-to-source Match Frame, browser/UI interaction, MCP or full KDL
parity. Those require separate acceptance.
