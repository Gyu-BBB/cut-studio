# PSD Interchange
- Import reads the embedded flattened Photoshop composite and adds a PNG asset. It does not expose or modify original Photoshop layers, unsupported color layouts are rejected, .psb is not supported; documents may need Maximize Compatibility.
- Export writes the current composited preview frame to a valid 8-bit, flattened RGB PSD. Photoshop native application testing and layered/color-profile round-trip are unverified.
- An isolated Mac Chrome profile tested Korean default, English labels, 8×8 PSD import, PNG pixel [255,0,0,255], timeline insertion and PSD download, and independent decoding using both macOS sips (PSD 1920×1080) and FFmpeg (sample RGB [255,0,0]). Test completed with zero browser JavaScript errors.
- A separate deterministic 8×8 four-color raw RGB round-trip through FFmpeg preserved every RGBA byte, and malformed header and excessive dimensions were rejected.

### Approved local PSD composite via MCP (XCH-06)

The operator stages a 0600 `mcp-media-import/<32-hex-token>.psd` in the
private store, then starts local stdio MCP with
`--approve-psd-composite-import APPROVAL_ID PSD_SHA256`. The tool
`import_approved_psd_composite` accepts only that token. It invokes the
same native decoder and asset registration used for ordinary composite
import. This MCP subset accepts PSD v1, 1–512 pixels per edge, uncompressed
opaque 3-channel RGB8 only, with no color-mode data, resources/profile,
layers, masks, smart objects, links or other structures. The generated
RGBA8 PNG must match the source's planar RGB values and fully opaque alpha.
Nothing is written to the original, and the new private PNG/metadata
registration is no-overwrite. Retrieve the opaque asset ID from the
receipt and attach it in Cut Studio as a registered image; the receipt
never exposes bytes, paths or hashes. There is no Photoshop host,
layered PSD, compressed, ICC, CMYK or higher precision claim.

Focused proof: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_psd_composite_browser.cjs`
with `CUT_STUDIO_MCP_QA_PYTHON` pointing at the official SDK environment.

### Approved local flat PSB v2 composite (XCH-16)

Use `--approve-psb-composite-import APPROVAL_ID PSB_SHA256` for one exact
owner-private 0600 `mcp-media-import/<token>.psb`. The client calls
`import_approved_psb_composite` with the token only. This separate mode is
not ordinary PSD import: it verifies PSB v2's 64-bit section declarations
and, for PackBits, exact 32-bit row lengths. It only accepts a flat opaque
RGB8 document with no metadata/resource/layer sections, raw or bounded
PackBits pixels, up to 512 pixels per edge and 2 MiB total. Native PSB
decoding and native PNG registration are used, and independently read
source pixels must match RGBA exactly. No original modifications,
media bytes, paths, ICC, layers, Adobe host, or large-document workload
claim. The output ID can be attached via Cut Studio's approved image action.

Focused actual Mac QA:
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_psb_composite_browser.cjs`
with the official SDK interpreter in `CUT_STUDIO_MCP_QA_PYTHON`.
