# MSK-04: approved rectangle translation tracking

`--approve-native-mask-track SOURCE_ID CLIP_ID TRACK_ID REVISION SOURCE_SHA256`
enables `apply_approved_native_mask_track` only for the exact approved
saved source, clip, track, revision and registered original SHA-256. It adds
a non-inverted, zero-feather rectangle, centered at (50%, 50%) and 25% of
the clip in each dimension, and writes the existing native translation
tracker's normalized position keys to a new private project. No path is
accepted or returned. It never edits existing masks, modifies a source,
publishes media or writes to the original project. Approval is single-use
on success. The same private staging and packet clock checks as native
stabilization limit it to one neutral silent 24/25/30fps H.264 MP4, up to
640x360, 2 MiB and 2 seconds, with at least a half-second analysis span.
Unknown/hard targets refuse without publishing. The bounds limit scope,
not the semantics of content: operators are responsible for authorizing
only non-sensitive material where adding this composition mask is appropriate.

Loopback-only Mac Chrome QA generates a 240x144, 24fps, one-second texture
patch with a colored geometric marker and known 2-pixel/frame movement.
It checks a wrong digest, a separately registered flat input with no
tracking seed, and exact approval/refusal/replay; manually applies 25%
rectangle and the native inspector tracking button, saves and reopens
each project, compares preview and six full decoded RGBA PNG frames, and
checks moving alpha bounds and retention of the warm marker independently.
Original project, MP4 and sidecar bytes must not change.

```sh
PYTHONPATH=.:qa "$SDK" -B -m unittest test_mcp_native_mask_track -v
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_PYTHON="$SDK" \
  nice -n 12 node qa/test_mcp_native_mask_track_browser.cjs
```

This does not track scale, rotation, ellipses or existing masks over MCP,
does not remove redactions, and is not a general tracking accuracy claim.
