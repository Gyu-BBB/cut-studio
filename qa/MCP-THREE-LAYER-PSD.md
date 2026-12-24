# XCH-09: approved three-source native layered PSD
`--approve-three-layer-psd PROJECT FRAME SHA256_JSON REVISION` opens
`preview_approved_three_layer_psd` and `export_approved_three_layer_psd`.
Hashes are exactly three registered PNGs in saved bottom-to-top track order,
including one optional muted track. Only a private root and image/PSD output
folders; one exact revision/frame and no arbitrary paths, source edits, or
publications. Metadata preview reads no PNGs. Export verifies all three
registered sidecars, PNG source hashes and pinned file identities, before
writing exactly one private PSD. Muted track pixels are never emitted in
the PSD (native visible-only output, **not** a hidden editable layer).
Reject effects, masks, privacy mosaic, overlays, adjustments, unusual
project colors, noninteger placement, nonnative scale, and unusual source
formats. Source RGB and alpha channels limited to 0/255; zero-alpha
hidden RGB rejected. Scope is 1280x720, full-canvas or small <=320 px
native-size sources, opacity 25/50/75/100%. Full-frame opacity remains
editable PSD layer metadata, placed small layer opacity is baked into
pixels as native UI does. Ordinary binary-alpha layers and composite,
not Photoshop-host fidelity or arbitrary alpha/color/transform support.

Verification: official SDK wrong approval, invalid hash count, unknown
path, stale project, changed source, one-time output, owner-only output
mode, original files unchanged. Existing XCH-07 official SDK regression
and static catalog schema passed. Actual isolated Mac Chrome generated
three synthetic red/green/blue source PNGs and exported two native
snapshots (all visible, upper muted). Independent decoded layer images,
bounds, names, visibility and opacity matched exactly for both; whole
embedded composite was within one 8-bit code value. No user media or
Photoshop host used; XCH-09 remains partial.

## Explicit separate hidden-layer preservation

The previous/default native visible-only exporter remains unchanged: it
omits muted layers entirely, including their pixel data. The new separate
exact authorization
`--approve-hidden-layer-psd PROJECT FRAME SOURCE_SHA256_JSON REVISION`
exposes only `preview_approved_hidden_layer_psd` and
`export_approved_hidden_layer_psd` in addition to default read-only tools.
**Hidden pixels remain recoverable in this file; this is not redaction.**
The preview explicitly reports this fact without reading PNG bytes.
Ordinary browser export does not receive or write hidden visibility flags.

This optional private output is restricted to the already approved strict
three registered binary-alpha PNGs on a 1280×720 frame, exactly one
explicit boolean-muted active ordinary raster track and two visible ones,
integer placement, native pixel scale, opacity 25/50/75/100%, no effects,
masks, adjustment, privacy mosaic or arbitrary source paths. All three
source digests, exact saved revision, private folders and original
sidecars/files remain guarded; no arbitrary or inactive hidden content is
added. The encoder writes source alpha and the PSD byte opacity separately
for all three raster layers, marking the muted layer with bit 1 of the layer
record flags (= 2, hidden) as defined in the [Adobe Photoshop File Formats
Specification](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
Layer records. The embedded RGB composite excludes the muted layer entirely.
The output is a one-time private owner-only file and never auto-shared.

`PYTHONPATH=.:qa python -B -m unittest qa.test_mcp_hidden_layer_psd`
uses only synthetic PNG data and official local SDK, no external rendering
or user media. An independent raw PSD record/plane decoder verifies the
hidden 160×90 blue raster flag=2, original alpha plane 255, opacity=191,
correct RGB bytes and bounds. Visible red/green overlap is independently
calculated for every one of 921,600 embedded composite pixels. The ordinary
export emits two visible records only and its full embedded composite
matches the hidden-layer output exactly. Existing PSD raster import reads
all three and verifies the hidden layer remains hidden with its independent
opacity and exact original pixel payload. Wrong, stale or changed
approvals, hidden source digest changes, malformed muted value, missing
muted layer, unknown path, duplicate export and visibility shape are
refused; original project and files remain unchanged.

This verifies an explicit bounded editable hidden-raster export and
reimport with raw-format evidence, not Photoshop host editing, arbitrary
hidden layer/effect/transform compatibility or general native UI support.
XCH-09 remains partial.

### Native opaque-visible opt-in candidate (separate from MCP)

The actual earlier native comparison measured 10,800 red bytes differing
at fractional visible opacity: Canvas 126 versus integer compositor 127.
Do not loosen equality or substitute a backend composite for the normal
visible-only output. This separate candidate is restricted to three ordinary
active 1280×720 PNG layers, exactly one explicitly muted: the two visible
layers must have clip opacity 1 and **every** original pixel alpha 255,
integer in-bounds placement and native dimensions (no resampling). PNG
decoder restricts 8-bit RGB/RGBA, optional sRGB/pHYs, no unknown
ICC/gamma/orientation/animation; RGB channels must be endpoints. The hidden
layer may have binary alpha and its own supported opacity byte; RGB behind
zero source alpha is refused. Visible source-over reduces to replacing whole
rows over opaque black, with no fractional rounding. It does not use or
change the MCP project planner or compositor.

The localized separate native button warns that hidden pixels are recoverable
and not redaction; cancel makes no request or snapshot. The server admits
strict project/clip/track structure before reading registered files, matches
authoritative sidecar and source signatures, independently reconstructs
visible pixels and requires exact RGBA equality with the same opaque Canvas
capture as default visible-only PSD. Project/frame/revision bind that capture.
No changed/symlink/forged/unknown-effect or arbitrary pixels produce a file;
the hidden raster is never mixed into embedded preview. The ordinary native
visible-only snapshot and MCP behavior are unchanged.

Pure synthetic dispatcher tests verify independent raw flags, opacity, exact
planes and full visible-only frame; rejects fractional visible opacity and
geometry before registered reads, nonopaque visible source pixels, forged
capture, links and changed inputs without HTTP bytes. Pure JS contract checks
KO/EN confirmation/cancel and unchanged default request. Run:

    PYTHONPATH=.:qa python -B -m unittest qa.test_psd_hidden_export qa.test_guarded_hidden_psd_browser
    node qa/test_psd_hidden_export_control.cjs
    node qa/test_guarded_hidden_psd_spawn.cjs

Actual isolated native Chrome proof (only in authorized quiet resource window;
do not run concurrently with render or regression):

    CUT_STUDIO_QA_GUARDED_HIDDEN_PSD=1 PYTHONPATH=. python3 -B -m qa.guarded_hidden_psd_browser

The wrapper preserves existing resource guard, isolated owned process group
and exact cleanup. The browser proof requires default/explicit entire
embedded RGB equality, both visible raw planes exact, hidden flag/opacity
and original hidden channels, Korean cancel, English confirmation, unchanged
original saved project and source hashes after reopen, and a separate
fractional visible-opacity project that returns 400 and no download. The
wrapper accepts only the exact positive result including fractionalRefused.
No actual browser has run on this candidate yet; neither native acceptance nor
general Photoshop compatibility, arbitrary hidden raster, or XCH-09 completion
is claimed.

Actual isolated Mac Chrome acceptance (0.161.0): 921,600 visible composite pixels exact; two visible and three total layer records; hidden flag 2, opacity 191 and 14,400 hidden pixels preserved; fractional visible-opacity project refused without a file. Owned group and scratch cleanup verified. No general native PSD or Photoshop host claim.
