# MSK-10 partial MCP: inspect an exact saved manual correction path

The separate approved local mode pins an exact saved project revision and
one track/clip identity. Its only purpose is to report the original saved
linear rectangle-motion keys, the stored clip-relative center overrides,
and base/effective centers on each frame with absolute timeline addresses.
A repeated call to the same revision is read-only. The data reader never
opens the media directory, analyzes pixels, edits/removes a correction, or
passes out source names, paths or content.

This report supports a single ordinary short CFR MP4 clip, a plain rectangle,
canonical linear tracking keys and native manual center overrides. Privacy
mosaics, existing effects, inverted/compound/refined masks, other layers,
retiming and nonlinear paths are refused. The report describes saved native
metadata, not who made the original keys or whether the tracker was accurate.
The source bytes are not verified because the tool does not read them.

Run qa.test_mcp_mask_track_report for the official SDK proof (including a
project store with no media folder). In qa/test_mcp_mask_track_report_browser.cjs
Chrome adds three center overrides to a synthetic colored clip through the
native inspector, saves, reopens, and requests the report for that exact
revision. All 12 actual exported 720 × 720 PNG mask centers are independently
measured from decoded alpha, with corrections only at relative frames 4–6.
The original saved trajectory remains unchanged and the report does not
write any file. Use CUT_STUDIO_QA_LOOPBACK_ONLY=1 and CUT_STUDIO_MCP_PYTHON.
