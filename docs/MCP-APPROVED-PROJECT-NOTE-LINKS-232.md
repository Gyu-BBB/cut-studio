# KDL-PRJ-04 / KUX-49: exact approved note anchors (source candidate)

New exclusive local stdio startup mode:

```text
--data-root <operator-selected absolute data directory> --approve-project-note-links <project-id> <canonical-saved-revision>
```

Only the `get_approved_project_note_links(project_id, expected_revision)`
tool is registered. The owner must explicitly bind one saved project and exact
canonical snapshot revision. An attempt to ask about another project or use a
different revision is refused before a project-file read. If that saved
revision changes, return a fixed refusal, not newly edited note data. There is
no ordinary project listing or other read/edit tool in this mode. The default
sixteen tools and all existing modes are unchanged. The static capability
catalog lists the new mode without authorizing it.

The operator root/project directory is pinned by the existing ProjectStore
descriptor boundary; only the selected native project basename is opened,
with nonblocking/no-follow flags, bounded bytes, ordinary owner file and
directory permission/identity checks and before/after path identity.
Use the exact existing MCP `_snapshot` parser and canonical revision, then
the exact native `project_notes.normalize` validator. This new mode's stricter
held-source read does not alter ordinary ProjectStore readers. No media,
registry, project list, source file, worker or application startup.

Return anonymous 1-based note ordinals in saved list order, exact sequence
frame positions (distinct equal-frame notes stay distinct), fps, note count,
and last clip end / whether an anchor is strictly after that clip end. Empty
and legacy absent notes both give an empty list. An end flag is not a physical
seek or source position; no project IDs, note IDs, titles, text, raw content,
paths, file bytes or edit authorization in the result. No mutation. A later
revision is not silently reapproved. Error text is closed.

Five deterministic source-prepared test methods cover native projection,
same frame/after-end/absent, wrong/stale approval, malformed/unsafe file and
exclusive strict factory/CLI contracts. Tests are prepared but unexecuted in
this source-only branch. Real official MCP SDK stdio verification requires
separate reviewed synthetic fixtures and fixed trusted hosted SDK2.4 transport
with default tool set, sole dedicated tool, strict invalid argument shape,
stale and file-refusal tests, unchanged bytes, no private output, network
denied. Native notes save/reopen already had distinct product proof; this does
not prove live SDK, UI, or full KDL-PRJ-04 / KUX-49 nor change any spec count.
No install/download/SDK execution or actual local project access performed.
