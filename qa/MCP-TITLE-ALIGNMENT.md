# GFX-02 partial MCP: exact saved title alignment

Local read-only mode: `--enable-title-alignment-preview` with
`preview_title_alignment(project_id, clip_id, track_id, text_align, expected_revision)`.
The value is exactly `left`, `center`, or `right`, matching the native
inspector and title renderer. The preview requires a saved ordinary
title and a matching source project revision. It does not infer an
alignment for missing metadata. No title text, fonts or paths are
accepted or returned; response fields are opaque IDs/revisions and
before/after alignment enums.

To publish one new private project, start an exclusive operator-approved
MCP process with `--approve-title-alignment-copy SOURCE_ID CLIP_ID TRACK_ID
ALIGNMENT REVISION` and call `apply_approved_title_alignment_copy`
with the same exact values. Other values, previous revisions, repeated
approval, invalid scope and unsafe project directory permissions are
refused. Only the new project ID and the one title's native `textAlign`
field differ from the source project. This mode does not modify title
content, font, style, effect, timing, position or the source project/file.
Unsupported composite/caption/animated/locked titles use the existing
ordinary-title guard. Text alignment is one part of the GFX-02 typography
feature, not complete MCP support for that requirement.

Verify locally using the existing official MCP SDK v2.4 environment:

```sh
PYTHONPATH=.:qa /path/to/mcp/python -B -m unittest qa.test_mcp_approved_title_alignment_copy
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_TEST_PYTHON=/path/to/mcp/python node qa/test_title_alignment_mcp_browser.cjs
```

The Mac browser test uses fully synthetic mixed Korean/English title
content in a dedicated private loopback app. The SDK writes the approved
right-aligned copy, and real Chrome editing separately selects right
alignment on a duplicate. Saved project fields correctly match, and
after reopening both their independently decoded PNGs are byte-identical.
The original left-aligned frame is measured to be in a different location.
