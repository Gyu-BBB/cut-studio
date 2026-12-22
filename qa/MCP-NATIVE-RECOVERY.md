### PRJ-03: exact native owner-private autosave restoration

`--approve-native-recovery-copy PROJECT SLOT SAVED_REVISION DRAFT_REVISION`
enables only the approved pair of `preview_native_recovery` and
`apply_approved_native_recovery_copy`. The operator passes the existing
native writer/project slot ID, not a path. The slot must already exist
inside an owner-private recovery directory, and the ordinary single-link
slot file itself must not be accessible to group/other users. The mode
never modifies directory or file permissions. It does not list other drafts.

The source saved project and native draft revisions are rechecked; stale,
malformed, unapproved or already-used requests produce no copy. This subset
covers already-saved plain A/V clips with changed timeline or source windows,
and optionally a changed project name; tracks, assets, clip IDs, ordinary
non-timing settings, markers and export bounds stay the same. Registration
metadata is verified without opening source media. The fresh private copy
uses the normal Korean native recovery suffix; neither source project nor
autosave slot is overwritten or discarded. No label, slot ID, raw content
or media paths in tool outputs.

The original directory/file may be 0755/0644 in some installations; those
slots are intentionally refused until an operator explicitly provides a
private existing store. No recovery of unsaved projects, dynamic
dependencies, new assets or general autosave setup in this subset.
The focused fixtures compare against the real isolated Mac Chrome recovery
button and exact decoded picture/PCM output.
