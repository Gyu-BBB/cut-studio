# KDL-MED02: two-level media-bin sorting

The existing media-bin name, folder, type and direct-use filters now combine
with an optional independent secondary sort. Primary/secondary criteria are
name (ascending/descending), source duration (short/long) and explicit
video → audio → image order. Secondary choices cannot repeat the primary
criterion family. Untimed images and missing durations follow timed assets
in either direction; genuine ties preserve authored project order. The
secondary control is disabled when primary order is the authored project
order. No sort/filter state changes a project, file, timeline, or proxy queue
order. Project switch resets all choices; Korean/English labels are provided.

Fixed guarded pure/mock acceptance reuses the six existing media-bin
projection, mounted controls and extracted pendingProxyIds checks, extends
mounted primary/secondary selection and reset, and adds a seventh
two-criterion oracle for type/name, duration/name, invalid choices, combined
filters, stable ties and immutable authored order. NOT RUN until separately
approved. This does not establish actual browser interactions, physical
accessibility, persisted ratings/descriptions/dates, MCP or full KDL-MED02
parity. No dependency or media reads.
