# PSD pixel layer import (XCH-08)
- Supported: PSD v1 RGB/8, normal nonclipped raster layers, raw, PackBits RLE, ZIP and ZIP with predictor channels, optional transparency. Layers enter as separate RGBA PNG clips at the playhead, with original names, bottom-to-top stacking, visibility, original position inside PSD bounds, and alpha multiplied by layer opacity. Off-canvas pixels are clipped to the PSD canvas.
- This is not layered PSD export. Layer masks, text, adjustment layers, smart objects, groups, effects, custom blend ranges, non-Normal blend modes, PSB, and color-profile round-tripping are not supported. Photoshop desktop itself was not run. Existing embedded-composite import remains available.
- Backend: `PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python3 qa/psd_layers_check.py` uses an authored deterministic PSD and FFmpeg PNG readback to verify Korean names, ordering, visibility, negative offsets, alpha, malformed/unsupported inputs and available-track capacity.
- End-to-end: standalone Chrome profile and separate engine, with a verbatim copy of production sources. Imported 3 layers (red background, hidden blue, half-opacity Korean-labeled green), checked bilingual labels and project save, and decoded rendered H.264 sample pixels: red [252,0,0], mixed [168,84,0], hidden-only region [0,0,0]. Zero page errors.
- Format reference: [Adobe Photoshop file formats specification](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/).

### Approved local PSD pixel layers via MCP (XCH-08)

The operator stages a 0600 `mcp-media-import/<32-hex-token>.psd` under a
private Cut Studio data root, then starts local stdio with
`--approve-psd-pixel-layers APPROVAL_ID PSD_SHA256`. The tool
`import_approved_psd_pixel_layers` accepts the token only. It uses the same
native rasterization as normal PSD layer import for a strict subset: one
or two ordinary normal-blend layers on a 16:9 RGB8 PSD v1 canvas no larger
than 320×180, with exact raw channels and embedded composite, plain
bounded names, in-canvas offsets, alpha, opacity and visibility. No
ICC/resources, masks, blend ranges, text, smart objects, folders, external
references, compression or Photoshop host claims.

It creates a new owner-private 720p30 project with disjoint editable tracks and
their private PNG assets. The native project is linked last; a publish conflict
rolls back newly linked assets without modifying preexisting files. An abrupt
process/OS loss before commit may leave unreferenced private assets, never a
half-written project. The input PSD is left unchanged. The receipt carries
only the new project ID/revision, source dimensions and layer count.

Focused actual Mac QA: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_psd_pixel_layers_browser.cjs`
with `CUT_STUDIO_MCP_QA_PYTHON` pointing at the official SDK environment.
