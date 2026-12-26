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

Exact intake now validates the known descriptor's typed **wire values**, not
merely numerical equality: integer `long` and floating `doub` fields are
distinct even when their decoded numbers compare equal. This applies to
nested warp, timing and transform/list fields, and the optional known
embedded open descriptor. Semantic descriptor names/IDs and the required
empty child ID cannot become valid by stripping authored NULs. Unknown wire
forms refuse before embedded PNG output, decoder calls or registration.
Previously supported canonical values remain accepted; the separate legacy
smart-raster source-copy route deliberately retains its previous semantics.
The internal embedded display filename is still not used or preserved;
this remains a newly identity-placed local source copy, not a full original
Photoshop document or object-identity roundtrip.

The independent in-memory fixture tests
`python3 -B -m unittest -v qa.test_psd_smart_wire_types` exercise ten typed
or NUL substitutions that the legacy semantic parser still accepts while
the exact importer refuses before its first file/decoder operation. They
also accept canonical independent source and writer descriptors, including
the already supported typed optional open descriptor. No external host,
actual media registration, HTTP or MCP execution is asserted by these tests.

The existing guarded native HTTP fixture now additionally submits all ten
independently authored wire substitutions in both preview (unconfirmed) and
confirmed-apply (the malformed source's **correct** SHA256), before the first
successful smart PNG registration. Each request must return the exact blocked
report and leave the original/replacement files, prior project, registry and
export inventory unchanged. This adds separate 10+10 refusal evidence to the
existing acceptance predicates; original preview/import/replace/restore/export,
nine malformed imports and six export refusals stay unchanged. Resource,
loopback, process group, output bound and cleanup gates are not modified.
The eight focused in-memory source/diagnostic tests are verified; the new
actual HTTP witness is held pending a separately approved quiet guard run.

## Binary-alpha smart source (source-only candidate)

The exact source route additionally supports a narrowly bound transparent
local PNG: RGBA8 sRGB identity object, both 0 and 255 alpha present, and
RGB=(0,0,0) at every fully transparent pixel. The PSD header has four
channels and the signed layer count is -1, with the first merged alpha
channel representing transparency. The authored layer planes, embedded PNG
bytes and all four RAW merged planes must agree exactly. Canonical
re-export retains that four-channel layout; the existing opaque three-channel
positive-count profile, descriptor checks, local restore source and
legacy source-copy reader remain unchanged. The transparent clip is a native
linked image source, not a reconstructed Photoshop composition.

The source-only test fixture authors and independently parses both source
and replacement documents, verifies exact binary alpha and PNG bytes
during replacement/restore export, and refuses partial or entirely
transparent data, hidden nonzero RGB, ambiguous all-opaque negative-count
data, wrong header/count/merged size, wrong merged alpha, cache mismatch,
and independently mismatching embedded PNG. No Photoshop text/host,
arbitrary smart object transforms/effects, browser interaction, actual
renderer or MCP acceptance is claimed.

Adobe Photoshop File Formats Specification, Layer info (layer count and
merged alpha): https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/

Held native HTTP acceptance candidate (separate explicit mode; requires
independent review and fresh unchanged resource guard; not yet executed):

    CUT_STUDIO_QA_GUARDED_PSD_SMART_EXACT_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_smart_exact_http --binary-alpha

It uses the same disposable 320×180 owned route/workspace as the original
opaque witness, independent signed layer count and four-plane wire oracle,
original/replacement source PNGs, save/reopen/replace/restore/reimport, and
11 additional malformed inputs refused in both preview and correct-digest
apply before any registration. Existing nine malformed imports, six export
refusals and 10+10 descriptor wire refusals remain. This is a held
no-Adobe-host witness; do not count XCH-10 complete.
