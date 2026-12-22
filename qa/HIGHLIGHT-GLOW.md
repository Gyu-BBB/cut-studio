# FX-13 · Highlight glow
Select an image or video clip, then use **효과 스택 → 하이라이트 글로우** / **Effect stack → Highlight glow**. Threshold (0–100%) gates bright RGB values, radius (1–24 layer pixels per blur pass) changes spread, and strength (0–200%) adjusts the added light. The effect retains layer alpha and cannot emit light from fully transparent pixels; this means it does not extend a cutout into transparent space. It is reorderable, bypassable, and saved with the native project. Project exchange refuses active glow rather than silently dropping it.

The renderer extracts alpha-weighted highlights, uses two separable box blurs, and adds the result to the original RGB. Two passes give a tapered halo. Output is SDR, not linear-light or HDR glow. Existing monitor scaling can differ on larger layers or projects, and video codec quantization can affect exported values.

Run `node qa/test_highlight_glow_browser.cjs` on the Mac with Chrome and FFmpeg. The browser test compares bright-patch width at two radii, strength and threshold controls, dark areas, fully transparent highlights, language, native save/reopen, actual PNG sequence and MP4 output. Fixture samples matched the browser within 5 RGB levels for lossless PNG and 8 for H.264 (8-bit).

## Local MCP: existing native highlight glow settings (FX-13 partial)

`--enable-highlight-glow-preview` enables the read-only
`preview_highlight_glow` tool. With
`--approve-highlight-glow-copy SOURCE_ID CLIP_ID TRACK_ID THRESHOLD RADIUS
STRENGTH REVISION`, `apply_approved_highlight_glow_copy` consumes one
exact approval and writes a separate private project. Threshold 0–100%,
radius 1–24 px, and strength 0–200% are all required integers. This only
changes the exact three values in one enabled canonical existing ordinary
highlight-glow row. Canonical mirror companions keep values and order;
other effect combinations, known HDR, complex compositing and ambiguous
rows are refused. No media is read or altered, and the source snapshot
is unchanged.

Official SDK stdio tests check the tool modes, exact values, stale
revision, and one-shot publication. Mac Chrome uses a generated warm
shape on dark neutral 720p still media in a three-frame project. Actual
inspector and MCP save/reopen outputs are byte-identical within decoded
PNG and within ProRes 4444. Starting at 100%/4px/40% and changing to
58%/12px/130% changes 10,728 PNG pixels by at least four RGB codes.
The local halo sample changed from RGB 22/22/22 to 97/60/43 in PNG
and 97/58/44 in ProRes. PNG alpha and distant color remained unchanged.
See the dedicated `qa/test_mcp_highlight_glow*` tests.
