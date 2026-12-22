# FX-03 partial MCP: built-in transition discovery

Opt in with --enable-transition-catalog. The read-only list_native_transitions
tool takes no parameters. It reports the regular native integer-CFR editor's
built-in palette: six families, 16 renderer identifiers, bilingual labels,
overlap frame ranges by project frame rate, format flags, and separate
single-clip picture fade semantics. A renderer flag is not a guarantee that a
given timeline or media file qualifies. The motion-match row also requires
clean opaque media and a valid landmark offset; opaque-output-only rows cannot
silently be exported as a transparent transition.

The operation never reads a saved project or any media, changes no project,
requires no edit approval, and does not expose the native editing modes or
install third-party transitions. It does not claim effects browsing, applying
effects or previewing rendered samples as part of this single tool.

Run qa.test_mcp_transition_catalog and qa.test_transition_duration in the
official SDK Python environment. qa/test_mcp_transition_catalog_browser.cjs
compares the same SDK result to both languages of the actual native Chrome
inspector, including all ordered labels and the real frame-input span for
an eight-second 30fps overlap. Set CUT_STUDIO_QA_LOOPBACK_ONLY=1 and
CUT_STUDIO_MCP_PYTHON to the official SDK environment. No export is needed.
