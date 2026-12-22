
### Empty track insertion (saved native copy)

With `--enable-track-insert-preview`, `preview_track_insert` reports the native
zero-based insertion index, same-kind ordinal and before/after track counts for
a saved revision. `--approve-track-insert-copy PROJECT TYPE REVISION` permits one
`apply_approved_track_insert_copy` with exactly those arguments. Supported
track types: `visual` (append) and `audio` (before first visual; index zero
if no visual exists). The native cap is 16. The name is generated in Korean;
no caller-supplied names, paths, media reads, live changes or track edits.
Existing track order, clips, source bytes and settings are unchanged.

Evidence: official stdio client exercises both placements, audio-only fallback,
the count cap, stale revisions, off-scope requests, default write denial,
approval reuse, response redaction and unchanged source bytes. The isolated
Mac Chrome test compares the audio insertion to the native toolbar, saves and
reopens the MCP copy and checks its 33 decoded video frames and PCM samples
against the original project's native export.
