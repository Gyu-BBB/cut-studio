# FX-01 partial MCP: opaque picture cross-dissolve

The optional preview validates a native-CFR project's exact revision, the ordered
outgoing/incoming clip IDs and shared track, and a whole-frame duration within an
existing two-clip overlap. Approval pins these inputs and permits exactly one
private project copy; the source timeline positions, trims, files and audio are
unchanged. Preview validates saved metadata, not actual media bytes or playback.
This operation does not enable the tool in the ordinary read-only SDK session.

The supported pair is ordinary MP4 video / JPEG still at the project aspect
ratio with neither clip linked, retimed, transformed, masked, faded, or already
transitioned, and no intersecting third visual clip. It does not create an
overlap, replace an existing transition, add an audio crossfade, or support
transparent dissolve output, general blends, other transition kinds or arbitrary
formats. A shorter duration keeps the native overlap length explicitly.

Run qa.test_mcp_approved_dissolve_copy and qa.test_mcp_capability_report in
the official SDK environment. Run qa/test_mcp_dissolve_browser.cjs with
CUT_STUDIO_QA_LOOPBACK_ONLY=1 and CUT_STUDIO_MCP_PYTHON set to that Python.
The latter compares 18 decoded RGBA frame hashes against a real Chrome manual
transition and verifies the exact RGB ramp over four frames of an existing
six-frame overlap at 720p30, alpha 255 on opaque output, and 28,800 decoded
stereo PCM samples against both manual and unchanged render baselines.
