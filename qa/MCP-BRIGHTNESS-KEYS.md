# MOT-08 partial MCP: two native brightness endpoints

An opt-in read-only preview and a separate one-use approved private copy
support the built-in SDR brightness parameter only. The operator pins the
saved native project revision, exact clip and track IDs, and two distinct
integer brightness offsets from −50% to +50%. The native transform
validator writes linear, normalized-time zero and one endpoints.
The render's last frame is before the exclusive end by one frame.

This is deliberately restricted to a short isolated ordinary PNG still,
with neutral base transform and no existing effects, privacy mosaic,
mask, animation, links or fades. No scripts, plugin names, arbitrary
parameters, asset reads, or changes to the original project are accepted.

The official SDK proof is qa.test_mcp_approved_brightness_keys_copy.
qa/test_mcp_brightness_keys_browser.cjs compares manual Mac Chrome and
approved-copy projects, checks reopened controls and three preview values,
and compares all 18 full 720p30 RGB frame hashes. Every decoded center
sample must follow the independent gray × (1 + brightness) expectation.
The codec may introduce a constant small RGB bias; the test separately
limits nominal RGB error to 6 levels and deviation from the expected
temporal rise to 2.5 after accounting for the first-frame offset. Both
paths retain identical source and project bytes. Browser QA uses
CUT_STUDIO_QA_LOOPBACK_ONLY=1 and CUT_STUDIO_MCP_PYTHON.
