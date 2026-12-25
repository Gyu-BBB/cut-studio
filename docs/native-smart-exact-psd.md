# Exact local embedded PNG smart-source PSD

**Import exact embedded smart PNG** creates a native linked-image clip from a
verified self-contained PSD smart-object document. **Export selected smart PNG
source PSD** exports the selected clip's current linked PNG as a new
identity-placed embedded object document, not a timeline-composite snapshot.
The existing local linked-source replacement and restore operations remain
unchanged. Exporting a replacement never overwrites the original local PNG;
restoring it and exporting again embeds the original bytes.

Bounded profile: one ordinary visible RGB8 sRGB full-canvas opaque raster with
matching cached and RAW merged RGB, one embedded opaque app-shaped PNG (up to
512×512, 2 MiB PNG, 8 MiB PSD), exact identity PlLd/SoLd descriptors in the
already supported schema, and one liFD v7 PNG record inside lnk2. Known
identity descriptor fields only; fixed non-path embedded filename on output.
No external/alias links, arbitrary descriptors, smart filters, warps,
transformed or hidden source, effects, crop, source opacity or unknown
metadata. Existing ordinary PSD smart-raster import remains separate.
Import preview is read-only, requires matching SHA-256 for explicit apply,
and verifies the exact registered original PNG before atomic publication.
Export verifies both the current and original registered PNGs when different.
Layer name is limited to exact safe 65 characters.

This uses the known, previously supported data-only descriptor format; it
does not claim actual Photoshop host interoperability, general smart-object
coverage, Photoshop text support, browser preview or MCP expansion.

Approved quiet isolated native HTTP witness (exact disposable worktree only):

    CUT_STUDIO_QA_GUARDED_PSD_SMART_EXACT_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_smart_exact_http

The independent 320×180 source author builds both original and replacement
PNGs and identity smart-object records. The native witness compares full
known descriptor bytes (only fresh UUID fields normalized), linkage IDs,
cached source planes, opaque merged RGB, and embedded exact PNG bytes.
It verifies linked source replacement and restoration via saved project data,
not browser clicks; selected-source exports and replacement reimport preserve
the original registered bytes. Malformed descriptor/link/cache/label inputs
and incompatible exports must leave the owned inventory unchanged.
