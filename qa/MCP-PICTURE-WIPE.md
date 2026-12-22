# FX-16 partial MCP: directional wipe

The optional preview validates the saved native-CFR source revision, the ordered
clip pair and their shared track, direction, and whole-frame duration inside an
existing two-clip overlap (at most eight seconds). It performs no media reads and
does not move or resize clips. Exact one-use approval additionally allows a new
private project copy. The original project, media, and audio fields are unchanged.
The default MCP server does not expose either wipe tool.

The four native directions are wipeLeft, wipeRight, wipeUp and wipeDown. Their
metadata/validation and exact approval are covered by model and official SDK
tests. Same-track ordinary MP4/JPEG pairs must fill the project aspect ratio
without complex compositing, linking, retiming, or an existing transition.
Unsupported compositing, arbitrary source formats, and sharing are out of scope.

Run qa.test_mcp_approved_wipe_copy and qa.test_mcp_capability_report in the
official SDK environment. Run qa/test_mcp_wipe_browser.cjs with
CUT_STUDIO_QA_LOOPBACK_ONLY=1 and CUT_STUDIO_MCP_PYTHON set to that Python.
The browser test uses opaque 720p30 ProRes. A real Mac Chrome manual left
wipe is compared with the approved SDK copy on all 18 full decoded RGBA frame
hashes. Four interior columns independently verify that the incoming color
covers a new quarter of the image at each exact frame, beginning at the left
edge. All 28,800 decoded PCM sample pairs must match both the manual and
unchanged native render. The other three directions are validated at the native
metadata level, not claimed as separate pixel tests here.
