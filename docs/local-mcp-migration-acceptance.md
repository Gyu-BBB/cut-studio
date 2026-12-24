# QA-05 · approved native EDL / FCPXML migration acceptance preflight

Not QA-01 native ZIP/package parity. This opt-in checks **operator-declared
migration requirements** against two native saved project snapshots after an
EDL or bounded FCPXML handoff, including intentionally lossy format warnings. It does not
approve a migration, check a real Adobe host or inspect user source media.

The operator stages three exact files in a private `mcp-media-import` folder
(mode 0600): `<token>.checklist.json`, `<token>.original.cutstudio.json`,
`<token>.reopened.cutstudio.json`. Supply the 32-hex token and exact SHA-256
for all three at startup:

```
--approve-migration-acceptance TOKEN CHECKLIST_SHA256 ORIGINAL_SHA256 REOPENED_SHA256
```

Call `get_approved_migration_acceptance_preflight` with the approved token.
Example synthetic requirements:

```json
{"version":1,"format":"edl","expectedCuts":2,"expectedSources":2,"expectedEffectCuts":1,
 "requiredLossesAbsent":["video-effects","source-audio","markers"]}
```

Scope: ordinary NDF native one-track hard cuts, up to four video sources and
eight cuts, no retime/transitions, no preview conversion or HDR.
The original must be an independent native project and reopened must have a
different project ID; compare exact clip frame geometry and same registered
source bindings/technical metadata. The shared native EDL serializer derives
format-specific omission counts using saved metadata only, discarding the
temporary in-memory EDL. Positive warning counts are checked against the
operator's required absence list. No output bytes, paths, names, project or
asset IDs, revision or source content are returned. No file I/O to media,
host validation, render or import is performed.

A missing required count, timing/source binding, metadata or prohibited loss
produces `requirements_missing`. Even when all declared requirements match,
the result is only `needs_user_approval`; acceptance is never automatically
recorded. The isolated native browser QA produces a real EDL with source
audio, one brightness correction and a marker loss; the import/reopen
preserves two source cut geometries, the user requirements are correctly
reported missing, and the native preflight warning counts match the SDK
report. Actual user reference projects and Adobe hosts remain unavailable.
QA-05 is therefore still partial.


## FCPXML 1.14 · silent same-rate native snapshots

Use the same staged filenames and approval flag. Set the checklist
`format` to `fcpxml` instead of `edl`. The exact digest scope and response
remain count/decision-only; no additional path or XML input is accepted.

- One native video track, up to four **saved silent** sources and eight
  nonoverlapping integer-rate (24/25/30/50/60 fps) video cuts; leading and
  internal gaps are preserved. A saved source clock bound must cover each
  source-in plus duration. Known HDR, VFR, nonzero source timecode,
  inconsistent stored audio or rate declarations, preview conversions,
  additional lanes and retime/transition structures are refused.
- The native FCPXML 1.14 offline serializer derives the original's warnings,
  using synthetic placeholder references and the stored source clock.
  Its in-memory output is read by the native FCPXML parser; the resulting
  ordered source IDs, timeline/source frame bounds, gaps, sequence size
  and frame rate must reproduce the original's geometry. This is not a
  user-supplied external XML inspection.
- Original and independent reopened saved snapshots must match the cuts'
  source bindings, source clock and registered technical metadata.
  Sequence dimensions/rate must match. Native import's volume=0 on a saved
  silent source is semantically neutral versus volume=1. Unexpected new
  adjustments or markers/range are rejected. For FCPXML, **any** reported
  native loss is a required-loss failure even if the checklist's
  `requiredLossesAbsent` is empty; no lossy case receives a favorable decision.
- No media byte, external host or actual source file identity is verified.
  A saved nominal rate/frame-count is not physical CFR certification.
  The result `needs_user_approval` only says this bounded data contract
  matches; it never records acceptance or publishes an artifact.

Reproducible metadata-only fixture: native isolated validation, native
serializer and native importer independently generate a 50fps, three-cut,
two-source saved project pair with two gaps (one at the beginning), then
the official SDK approval path compares them. Same counts with wrong gap,
wrong source trim/assignment, different dimensions, altered metadata,
unexpected adjustments and silent source-clock violations fail. Brightness,
marker and export-range omissions are reported and blocked even with an
empty absence checklist. Existing EDL and native FCPXML unit behavior remains
unchanged. No actual user project, physical media or Final Cut/Premiere host
has been tested; QA-05 remains partial.
