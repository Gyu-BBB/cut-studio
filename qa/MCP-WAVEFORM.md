# AUD-03: local MCP source waveform

Start an isolated approved stdio host with
`--approve-clip-waveform PROJECT CLIP ASSET IN OUT REVISION SOURCE_SHA256`.
The request to `get_approved_clip_waveform` supplies the exact project, clip,
half-open timeline frames and saved revision. The operator additionally binds
the registered source ID and exact SHA at startup. Unknown requests are
rejected without decoding. A matching source check attempt is one-shot.

This mode is read-only and decodes the staged original only. It is limited to
one native, independent, unretimed audio clip up to one second and a private
registered, canonical 48 kHz PCM16/24 mono/stereo WAV up to two seconds.
The source timing is rounded to milliseconds like the timeline waveform UI.
The response contains timeline frame geometry and at most 320 signed min/max
envelope pairs in thousandths of full scale. It does not return original audio,
a source path/name, post-EQ or mixed output peaks, or any file attachment.

QA: run `CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_waveform_browser.cjs`.
The synthetic one-second WAV has independently set quiet, 0.25 FS and 0.75 FS
segments. At timeline frames 6–30, source starts at 0.1 seconds and the
native browser SVG/API and official MCP client match all 320 bins at 2.5 ms.
The test excludes the recording edges, checks stale/wrong requests and SHA,
and verifies the input/project bytes are unchanged.
