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
