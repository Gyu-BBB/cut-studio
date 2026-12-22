# FX-21: Photo filter gallery

Open **Photo filter gallery** on an image clip. Black and white, posterize, emboss and whole-image pixelate have clickable preview thumbnails and a side-by-side current/candidate image. Selecting a thumbnail never alters the project. **Apply selected filter** adds one ordinary, removable effect to the current stack. Existing effects, original media and timing are unchanged. Up to eight effects are allowed.

Gallery previews compare effects in source-image space: no masks, LUTs, clip positioning, project compositing or size-dependent geometry is represented. Browser previews can be downscaled on large photos. Pixelate uses the existing mosaic effect across the image, not a promise of privacy redaction or a tracker. Grayscale/emboss use SDR color, preserve alpha, and are not exchanged through EDL/XML; native projects store the effect, and PSD stores the raster result, not editable Photoshop filters. No external filter plugins.

Mac Chrome: `PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 10 node qa/test_photo_filter_gallery_browser.cjs`. Five samples per filter compared across gallery preview, the real PNG download, and decoded flattened PSD; all matched on the 720×720 fixture. Explicit checks verify grayscale channel equality and the emboss response on a luminance edge. Preview selection, apply, undo, reopen and English were exercised. The FFmpeg grayscale/emboss render implementation and source alpha have a separate 8×8 test in `qa.test_photo_filters`.

## Local MCP: an existing native Posterize effect (FX-21 partial)

`--enable-posterize-levels-preview` exposes read-only
`preview_posterize_levels`.  `--approve-posterize-levels-copy SOURCE_ID
CLIP_ID TRACK_ID LEVELS REVISION` additionally exposes one exact
`apply_approved_posterize_levels_copy`.  Levels must be integers 2–32.
This changes only one existing enabled, canonical Posterize effect on an
ordinary visual clip. The original media and project are untouched and
separate private copy publication is once-only. Canonical mirror and gray
companions retain settings and order; ambiguous stacks, known HDR, and
complex or retimed clips are refused. This is not MCP gallery-wide parity.

The targeted official SDK tests cover strict argument bounds, stale
revisions, exact approval and unchanged original data. In Mac Chrome a
synthetic 720p gray ramp was changed from 32 levels to 5 through both the
native inspector and real MCP copy. Decoded RGBA PNG and ProRes 4444
matched within each format between the two approaches after save/reopen.
An independent scan found PNG codes 0, 64, 128, 191, 255 and ProRes
codes 0, 63, 127, 191, 255; 828,000 PNG pixels differed from baseline by
at least four RGB levels. Alpha and source bytes were unchanged.
