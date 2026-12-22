# FX-17 partial MCP: picture push and slide

Project, revision, ordered outgoing/incoming clip IDs, shared visual track,
whole-frame duration and one of eight native push/slide directions are all
pinned in the separate operator-approved mode. Preview uses saved metadata
only. Exactly one new private project can be saved; neither the source
project/media, the clip positions/trims nor the audio settings are modified.

The common overlap guard allows a pre-existing two-clip ordinary MP4/JPEG
overlap in a native-CFR project. A third visual over the overlap, lower track
composite, existing transition, retiming, linking or transforms are refused.
This does not enable ordinary MCP writes, introduce an overlap, change stereo
mixing, or extend the native transparent-output support limits.

Run qa.test_mcp_approved_spatial_transition_copy in the official SDK Python
environment. For native proof run qa/test_mcp_spatial_transition_browser.cjs
twice with CUT_STUDIO_QA_SPATIAL_KIND set to pushLeft or slideLeft, alongside
CUT_STUDIO_QA_LOOPBACK_ONLY=1 and CUT_STUDIO_MCP_PYTHON pointing to that Python.
In each Mac Chrome comparison, 18 full decoded RGBA frame hashes match the
manually edited output, and 28,800 stereo PCM sample pairs match manually
edited and no-transition renders at 720p30. The outgoing marker moves by
half the frame width in push but stays covered in slide at the midpoint.
All eight kinds are checked for metadata fidelity; pixel proof uses left entry.
