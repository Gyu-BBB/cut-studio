### CUT-08: exact synchronized right-edge ripple shortening

`--enable-sync-ripple-trim-preview` exposes `preview_sync_ripple_trim`.
`--approve-sync-ripple-trim-copy PROJECT CLIP TRACK END_FRAME
SYNC_TRACK_IDS_JSON REVISION` allows one matching
`apply_approved_sync_ripple_trim_copy` in a new private project. The sorted,
distinct 1–3 peer IDs must be exactly the other tracks already opted into
native Sync Ripple in that saved revision. The MCP operation never enables
or disables sync flags.

A nonempty ordinary A/V clip is shortened at the right edge. Up to eight
downstream ordinary clips across the selected and synced tracks shift by
exactly the cut duration. At least one synced peer actually shifts. Existing
source windows, track settings and unaffected clips remain unchanged.
The native peer guard uses the removed suffix: a clip that crosses that
interval fails closed. Locked/special tracks, linked/retimed material,
transitions, conflicting overlaps and mattes reject the whole plan. No
left/growing edits, arbitrary paths, media reads, live changes or remote access.

Official SDK tests exercise preview and exact approval, source immutability,
peer membership, geometry and rejected late invalid clips. Native Mac
Chrome persists the actual Sync Ripple toggle, performs the six-frame
right-edge drag, then compares separate saved/decoded native and MCP outputs.
