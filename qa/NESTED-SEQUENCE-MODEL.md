# CUT-17 · Linked sequence model milestone (not connected to the editor)

The workbook acceptance is: **use a child sequence as one unit in a
parent timeline; changes to the child appear in parent playback and
export**. This commit provides the frame-domain model, not those app
features. The normal Cut Studio project schema, playback, export, MCP,
and package import are unchanged. Do not enter these standalone model
documents into the app or report CUT-17 done.

`nested_sequences.py` validates a closed, same-FPS graph of one-lane
sequences. Every sequence has a fixed duration. Each item is either a
range of trusted local media (provided separately as a frame count) or
a range of a child sequence in the graph. Parent and source bounds are
integer frames and half-open; gaps are not stretched or filled by stale
frames. Items in each lane do not overlap. Media paths, arbitrary
metadata, out-of-project links, missing children, duplicate IDs,
unreachable children and cycles are rejected. The parser has strict
byte, item, graph depth and flattened output budgets.

The resolver returns ordinary media leaf ranges in **absolute parent
frames**, each with its stable per-instance path. A read-only graph and
a checked copy-on-edit operation make one child edit affect all of its
linked instances. Parent windows must still fit the replacement child,
and the previous graph remains unchanged after an invalid or stale
edit. No files, library assets, renderer process, or user project are
read or written by the model.

Not supported yet: nested clip UI, drag/trim in the parent, parenting
existing Cut Studio projects, mixed profiles/FPS, audio, native visual
effects, composited child tracks, interchange, or real parent
preview/output. First integration should use one common resolver for
preview and export; never silently flatten an unsupported editable
graph in the live editor.

Run `PYTHONPATH=. python3 -B -m unittest qa.test_nested_sequences`.
Synthetic tests cover boundary windows and gaps, two linked instances
reflecting an edited grandchild, optimistic revision and strict shape
validation, malformed JSON, fan-out limits, and per-frame agreement with
an independent reference resolver.

## Read-only preview-to-export milestone

The local `POST /api/nested-preview` bridge accepts
`{graph, assetIds, width, height}` and returns
`{project, graphRevision, previewOnly: true}`. It does not write or
modify projects. The returned **ordinary** timeline has a locked visual
track and materializes the current graph revision for existing native
preview and H.264 rendering. A downstream caller may explicitly create
a separate snapshot; it must not replace a user's original project.
Child edits require rendering a fresh snapshot. Snapshot IDs incorporate
the graph revision and dimensions; item IDs remain stable across edits
that retain the same parent/child instance path.

This tranche accepts a same-FPS, one-lane graph of registered static PNG
stills only. Video, audio, APNG, other image codecs, trailing blank root
tails, unsupported dimensions, nested timelines with effects or child
overlap, and external paths are rejected, not silently omitted. The
profile is limited to the supported HD/square/portrait presets; this is
not a 4K benchmark. It creates no new nested fields in native project
files, and there is still no product timeline nest editing UI. Snapshot
locks prevent ordinary timeline edits but are not access control.

`node qa/test_nested_preview_browser.cjs` keeps a synthetic graph in a
separate JSON file, opens a snapshot in the real Mac editor, renders
ordinary H.264, then revision-checks a shared child edit and repeats.
Both fixed parent placements update; intro, internal blank interval,
and end card remain unchanged. The read-only API leaves current project
files alone; the QA harness explicitly saves and reopens disposable
copies through the existing app path. Prior snapshot and original PNG
bytes remain unchanged. `qa.test_nested_preview` checks input
provenance, duplicate JSON members, animated PNG rejection, and
boundary conditions.

## CUT-17 standalone nested workbench (experimental)

Open **중첩 편집 · Nested** from the editor top bar. A new graph starts
with one child and two linked parent instances. Set the start frame,
source frame or duration independently on each parent instance. Select
the child to change the still or edit its frame interval. **Apply**
validates the graph and refreshes parent playback and scrubbing. Save a
separate editable JSON and reopen it on the same installation. The file
contains managed media IDs, not paths or copies of the media. MP4 travels
through the ordinary renderer using only the last applied snapshot, and
is unavailable while row edits remain unapplied.

The endpoint verifies the submitted graph revision and refuses overlaps,
invalid child boundaries and non-PNG inputs before accepting a new graph.
This is a working-copy guard, not a filesystem concurrency lock. No
ordinary project is created or overwritten; explicitly uploading a PNG
registers it in the media store. No audio, video, cross-install portable
bundle, new graph node authoring, or ordinary timeline nesting is claimed.
Canvas and FFmpeg can differ in resampling/encoding at edges.

The loopback-only Mac Chrome test test_nested_workbench_browser.cjs
opens the product entry, uploads two synthetic PNGs, independently
moves one instance, edits the child, saves and reopens a browser download,
plays and scrubs the parent and decodes 72 frames of H.264. Tested interior
pixels are within five levels per channel at starts, gaps and final frame.
It also checks stale and invalid edits leave the working revision intact,
and the normal project store remains untouched.
