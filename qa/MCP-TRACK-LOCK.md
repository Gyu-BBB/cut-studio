### CUT-12: exact saved native track edit lock

`--enable-track-lock-preview` exposes `preview_track_lock`.
`--approve-track-lock-copy PROJECT TRACK TRUE_OR_FALSE REVISION` allows one
matching `apply_approved_track_lock_copy`. The locked state is a strict
Boolean; already-matching values are rejected rather than creating a copy.
The only state change is the selected track's explicit native lock flag in
a private copy, plus the copy's new ID. The original remains byte-identical.

The native UI may unlock a locked track, so this tool may also explicitly
unlock it. This narrow permission is used only by the lock-state planner.
All ordinary edit validators still reject locked tracks. Track names,
assets, clips, timeline ordering, visibility, mute and rendering are not
changed. No edits on the live project; no remote/media/file access through
the locked-state tools.

Official SDK verifies previews, source bytes, scope fences, exact Boolean,
and refusal of clip trim on the locked copy (accepted on the unlocked
copy). Isolated Mac Chrome confirms native track settings and reopened
lock state prevent Delete and leave both decoded picture and PCM unchanged.
The row's rename action is not added by this feature.
