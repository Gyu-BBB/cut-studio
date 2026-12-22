# FX-19 partial MCP: exact native landmark motion match

Opt-in preview checks two ordered, isolated, ordinary JPEG stills on an
existing same-track overlap and one whole-frame transition interval. Exact
operator approval additionally pins the two signed integer landmark offsets
(−15% to +15% of stage size; not both zero) and the saved project revision.
A single private copy gets native matchMove transition metadata. Neither
clip is moved; names, timings, source pixels and original project remain
unchanged. This is the existing native warp, not landmark detection.

The narrow supported case is a clean same-aspect JPEG pair at no more than
720p pixel count, with no existing effects, privacy covers, masks,
compositing stack, peer links or retiming. Duration must be at least 0.25
seconds, within the saved overlap, and at most 16 frames. The existing
opaque-output restriction is unchanged; arbitrary warp models, video
sources, and transparent output are not supported by this MCP mode.

qa.test_mcp_approved_motion_match_copy covers the targeted official SDK.
qa/test_mcp_motion_match_browser.cjs uses two synthetic shifted red
landmarks and verifies both native manual and approved SDK copies after
save/reopen. Native 720 × 720, 24fps MP4 outputs must match across 36
full decoded RGB frame hashes; midpoint landmarks align into one rather
than the unwarped ghost pair, and the before/after positions and edge
extension are independently checked. Set CUT_STUDIO_QA_LOOPBACK_ONLY=1
and CUT_STUDIO_MCP_PYTHON for browser QA.
