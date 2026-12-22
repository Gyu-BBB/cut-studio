# COL-10 partial MCP: adjust an existing scoped SDR RGB group

The optional preview and separate one-use approval pin an exact project
revision, an existing RGB owner track, its two ordered target tracks and
three signed integer channel offsets (−64 to +64). A private copy changes
only the saved RGB vector. The already-enabled route, its rectangular bounds,
track order and source media are left intact. This is separate from the
group brightness command and is not a color grading, RGB curves, or video
routing command.

This proof covers an isolated still project with exactly three independent
plain PNG clips: one on each targeted track and one on an unselected track.
The group owner is a distinct empty visual track. Existing effects, masks,
privacy compositing, non-native/wrapped assets, accompanying brightness,
disabled groups and video-inclusive groups are rejected. No media are read by
the MCP tool.

Run qa.test_mcp_group_rgb in official SDK Python. The isolated Mac Chrome
qa/test_mcp_group_rgb_browser.cjs compares a manual setting and separately
approved copy after save/reopen at 720p. The still PNGs must match at every
decoded RGBA byte. It separately checks exact RGB change in both targets and
that unselected/exterior pixels match the initial baseline, including whole
exterior strips. Set CUT_STUDIO_QA_LOOPBACK_ONLY=1 and
CUT_STUDIO_MCP_TEST_PYTHON for the browser proof.
