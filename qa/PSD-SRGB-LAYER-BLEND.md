# XCH-17: basic sRGB layer blends in layered PSD export
The existing single-layer PSD and PNG exports are unchanged. The existing Layered PSD button still writes the actual browser snapshot as its embedded composite, and can now preserve the top layer's Multiply or Screen mode (Adobe blend keys `mul ` and `scrn`). The lower and upper raster channels remain separately editable in the file. The previous export refused all non-normal blends.

Scope: two visible image clips on distinct tracks at the requested frame, Normal opaque full-canvas lower layer, Multiply or Screen upper layer, no transition/track matte, 8-bit sRGB profile, up to four million pixels. Layer transforms/opacity are rasterized as before. The writer independently checks the embedded browser composite against the W3C formula for every pixel (≤2 levels per RGB channel for roundoff), and refuses to make a layered file if colors or lower coverage do not match. Overlay or complex stacks still refuse; use composite PNG for those cases. The separate **Import PSD blend pair** button can reopen these files as two editable tracks in an empty, matching-size project. Ordinary PSD import remains unchanged. This is a Cut Studio ↔ PSD round-trip for the native pair only, not Photoshop-host validation. Photoshop custom blend-gamma settings and complex adjustments/styles/smart objects were not verified.

References: [Adobe PSD specification, ordinary layer record](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/) and [W3C compositing, separable modes and simple alpha compositing](https://www.w3.org/TR/compositing-1/).

Mac check: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_psd_blend_browser.cjs` downloads two actual synthetic PSDs in an isolated Chrome profile. Decoded composite samples match browser and independent reference with zero channel-level difference in tested pixels. Tests independently read two Adobe records and raw channel samples, including partially transparent upper pixels, and confirm Overlay emits no PSD request. Python tests also check refusal on transparent base or mismatched composite.

Round-trip check: add `CUT_STUDIO_QA_PSD_ROUNDTRIP=1` to the command above. The importer requires the exact local sRGB resource, a plain RGB8 header, two ordinary raw RGBA records, a raw RGB composite, and no other edit data. It verifies composite consistency before writing any media, preserves the upper blend setting, and never substitutes a flattened import. Chrome compares both imported full RGBA files against their original fixture (alpha exact, RGB within 1), then saves/reopens both projects and checks the W3C preview at the same samples.

### Exact fully opaque native two-raster Overlay PSD

The existing unmasked editable sRGB PSD blend-pair route additionally
supports the standard PSD Overlay key `over` for exactly two raw
RGB8 raster layers on the matching canvas: a normal opaque base and
a fully opaque, full-canvas Overlay upper raster (both record opacities
255, maximum 1,000,000 canvas pixels). The new scope requires an exact
positive two-layer count, local trusted sRGB tag, full-canvas geometry,
no extra mask, custom blending range, adjustment/effect, clipping,
visibility or unsupported layer metadata, and a matching full raw
merged RGB image. It does not extend masked combined blending or
RGB16, nor change the existing Multiply/Screen path or tolerance.

The independent exact RGB comparison selects Overlay's piecewise
formula from the original LOWER channel (below 128: 2×lower×upper/255;
above: 255−2×(255−lower)×(255−upper)/255), with nearest integer
rounding. Every merged RGB component must match exactly; even a
one-code mismatch or partial alpha/opacity is refused. Both original
RGBA layer sources stay separate. Native consent returns the PSD SHA
and requires the same exact digest on confirmation; switching bytes
or mode after approval is rejected. The two complete PNGs and metadata
are verified in owner-local staging before exclusive hardlink publication.
A handled staging failure or collision is rolled back; the sequential
hardlinks are not crash-atomic or invisible to concurrent readers.
The localized native import recognizes Overlay as an editable blend.
The layered snapshot PSD writer supports the same exact opaque
Overlay scope; the native UI checks unmodified full-canvas placement
before attempting the export. A browser-composited snapshot whose RGB
does not meet the exact oracle is refused rather than flattened or
quietly substituted.

Tiny independent raw PSD fixtures verify values across both sides of
the Overlay branch, full source RGBA and trusted ICC, exact merged
bytes and native binary writer roundtrip, opacity/alpha/geometry/
mask/visibility/count/merged mismatch refusals, stale cross-mode
approval, and private stage rollback. Existing unmasked Multiply/
Screen and masked combined pair pure tests are unchanged except the
old format-rejection test now correctly recognizes Overlay. No actual
browser, HTTP, media/render, SDK or Photoshop host was run.

    PYTHONPATH=. python3 -B -m unittest qa.test_psd_overlay_pair qa.test_psd_blend qa.test_psd_blend_import qa.test_psd_masked_blend

### Exact opaque Overlay guarded native HTTP candidate

    cd /private/tmp/cut-psd-overlay-170
    CUT_STUDIO_QA_GUARDED_PSD_OVERLAY_PAIR_HTTP=1 PYTHONPATH=. \
      /opt/homebrew/bin/python3 -B -m qa.guarded_psd_overlay_pair_http

Separate opt-in uses the earlier strict native HTTP kernel loopback
profile, fixed owned private temp/server/process group, recursive
bounded stage inventory (including owned hardlink publication), exact
result evidence and original resource/idle limits. Native registration
uses existing local ffprobe on two synthetic owned stills, no browser,
media playback, video/render process, actual Adobe, SDK/MCP,
ordinary user app, or external source.

The independent 1280×720 tagged synthetic fixture uses patterned
opaque RGB8 base and upper, including lower-channel samples below
and above the Overlay branch point. Native preview must return
its exact SHA and read-only Overlay notice; another valid source
must not reuse approval. Native confirmed import verifies exact
two registered full-canvas PNGs and ICC (1,843,200 source pixels),
separate Overlay geometry/opacity and native save/reopen, leaving
the prior project's bytes unchanged. The native binary snapshot API
receives the independently verified original source-plane values and
oracle merged RGB, then a separate raw PSD parser witnesses the
complete exported channel records, standard `over`/Normal key and
all 921,600 merged RGB pixels. Exact re-import preview is read-only.
The snapshot route is **not** a native browser compositor test.

Missing layer capacity, partial alpha, partial opacity, or a
one-component merged discrepancy are refused; binary snapshot
partial alpha and one-component mismatch also refuse. The approved
PSD SHA, prior project, registered PNGs and whole private data
inventory remain unchanged by refusals and preview/export.
Only pure source/guard and exact snapshot witness tests have run.
Actual guarded HTTP execution awaits a separate quiet slot and
cannot establish Photoshop host or browser-render compatibility.
