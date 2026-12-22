### Empty track reorder (saved native copy)

With `--enable-track-order-preview`, `preview_track_order` validates one
ordinary empty audio or visual track and its exact same-kind neighbor.
Directions match the native track-settings UI: up is a larger stored index,
down is a smaller stored index, skipping the other kind. The command
`--approve-track-order-copy PROJECT TRACK NEIGHBOR DIRECTION REVISION`
allows one matching swap, in a new private copy. It does not mutate the
original, remove tracks, open media or render. It rejects occupied source
tracks, missing neighbors, locked tracks, special roles, matte dependencies,
and invalid snapshots. A single-track sequence has no eligible swap; a valid
16-track sequence can reorder without changing count.

SDK tests use a fixture with an interleaved audio row and verify exact preview,
copy, privacy, boundaries, stale/off-scope approvals, shared read-only default
and byte-preserved original. The Mac Chrome test compares the native
track-settings arrow to the MCP copy, saves/reopens the copy, and verifies 33
decoded video frames and PCM audio against the unmodified original export.
