# QA-05 · approved native EDL migration acceptance preflight

Not QA-01 native ZIP/package parity. This opt-in checks **operator-declared
migration requirements** against two native saved project snapshots after an
EDL handoff, including intentionally lossy format warnings. It does not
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
