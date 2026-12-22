# MOT-01 partial MCP: paired position endpoints

The read-only preview and operator-approved private copy accept four integer
coordinates (start X/Y and end X/Y, 0–100% of the stage), the exact project
revision, and target clip/track IDs. They apply only to one neutral still
without linked media, masks, effects, fades, retiming, other visual layers,
or previous motion. Two distinct endpoints are required for movement.

The native position validator saves two motion keys: at normalized time zero
and one, with linear interpolation and unchanged base transform. A clip's end
is an exclusive timeline boundary: its last exported frame is just before the
second key, not a duplicate endpoint. Timing, media, audio, and source project
stay unchanged. This cannot add arbitrary key times or eased curves, edit
existing motion, or apply to video and text.

Run qa.test_mcp_approved_position_keys_copy in the official SDK Python.
qa/test_mcp_position_keys_browser.cjs uses a real Chrome manual edit and a
separately approved SDK copy of an identical isolated synthetic still. It
checks both reopened controls and preview at three positions, all 18 decoded
RGB frame hashes at 720p30, and all 18 independently expected X/Y centroids.
Set CUT_STUDIO_QA_LOOPBACK_ONLY=1 and CUT_STUDIO_MCP_PYTHON to SDK Python.
