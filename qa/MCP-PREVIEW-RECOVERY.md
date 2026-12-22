# MED-05 partial MCP: restore one missing native browser preview

The separate approved local stdio mode takes an exact saved project revision,
its ordinary clipped video asset ID and an original-media SHA-256. It repairs
only an already-registered native preview which is missing from disk. The
ordinary read-only MCP mode cannot recover previews, change project/media
metadata, choose a destination, overwrite an existing derivative or create a
proxy. Operator approval is one use; another session also refuses an
existing preview so a second approval cannot replace it.

The supported input is a bounded local SDR ProRes 422 MOV: 320×180, 30fps,
zero origin, up to six consecutive frames (0.2 seconds), matching zero-origin
48 kHz stereo signed PCM16 and a maximum of 1 MiB. Before processing, the
tool reads from pinned private project/media directories, copies only the
exact hash-matching source into private staging, validates both stream
clocks and publishes without overwrite. The resulting native H.264 yuv420p
and AAC-LC derivative is separate from the original. This is not a general
ProRes/ALAC import or recovery path for arbitrary sources.

qa/test_mcp_preview_recovery_browser.cjs uses an isolated Mac Chrome project.
It normally imports a six-frame synthetic MOV and keeps a copy of the generated
derivative, removes only the fixture derivative, exercises exact digest/revision
and refusal policies with the official SDK, restores the derivative byte for
byte, and opens it in the native source monitor using /preview. Decoded native
picture-frame hashes and audio bytes of original-source export before and
after recovery are identical. Set CUT_STUDIO_QA_LOOPBACK_ONLY=1 and
CUT_STUDIO_MCP_QA_PYTHON to the official SDK Python.
