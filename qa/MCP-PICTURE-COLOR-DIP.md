# FX-18 partial MCP: dip to black or white

A separate read-only preview and an explicitly approved, one-use private copy
can set a native color dip on an existing ordinary same-track overlap. Approval
pins both ordered clip IDs, their track, the exact project revision, dipBlack
or dipWhite, and the whole-frame duration. It never changes clip placement,
source trims, audio settings, media files, or the original project. The default
server does not expose either color-dip tool.

The same narrow native-CFR two-clip guard as the other transition modes applies:
ordinary MP4/JPEG, matching stage aspect ratio, no third intersecting visual,
existing transition, retime, matte or linked media. Transparent ProRes 4444
retains the native rejection; color dips are not represented as alpha dissolves.

The targeted official SDK test is qa.test_mcp_approved_color_dip_copy.
On Mac, run qa/test_mcp_color_dip_browser.cjs with CUT_STUDIO_QA_DIP_KIND
set to dipBlack or dipWhite, CUT_STUDIO_QA_LOOPBACK_ONLY=1 and
CUT_STUDIO_MCP_PYTHON set to the SDK Python. The 720p30 test verifies all
18 RGB/A frame hashes versus real Chrome manual editing, each frame's red
to exact center color to blue progression, and all 28,800 stereo PCM sample
pairs against both manually edited and effect-off native output. It also
verifies the actual native transparent MOV rejection, not just a help string.
