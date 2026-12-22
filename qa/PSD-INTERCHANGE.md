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
