# Exact ordinary multilayer PSD (RAW / PackBits / ZIP input)

**Import exact multilayer PSD (RAW/RLE/ZIP)** uses an otherwise empty matching
canvas. The original raster bounds are retained on each ordinaryExact track
(including all-zero-alpha padding inside the authored rectangle). The Layers
panel displays those bounds. Existing native controls can change layer names
and byte-representable opacity. Printable, already-trimmed layer labels (up to
80 UTF-16 units) retain punctuation in native save/reopen and export; separate
registered PNG names remain safe and usable. Invalid label edits are refused. **Exact multilayer PSD** exports the eligible
current frame as standard top-down raw PSD; retaining the compression format
is not necessary for the lossless raster roundtrip.

Scope is PSD v1, trusted local sRGB RGB8+A, 3–5 visible normal raster layers,
one whole-canvas opaque base, and partial upper contributions so no lower
source is completely concealed. Maximum 1,000,000 canvas pixels, 8192 per side
and 24 MiB input. RAW, standard PSD v1 PackBits and bounded ZIP/ZIP with
8-bit prediction are accepted for each layer plane and the independent
embedded merged RGB. PackBits row lengths are exact 16-bit big-endian counts,
with bounded per-row packet data and exact sample count; truncated or overlong
tables/rows, malformed or unsupported compressed streams, hidden RGB,
non-normal layers, effects, masks, groups, custom blending ranges and
unverified profiles are refused. Every source channel and the complete
embedded merged RGB must agree with the bounded native composition rule
before publishing assets. Registered PNG sources are verified and staged
together after digest-bound explicit confirmation.

The exact export preserves the stored authored rectangles, names, layer
order, byte opacity and source pixels (raw canonical encoding). It refuses
unsupported effects/transform/visibility or nonzero source pixels outside
the original crop rather than silently infer a new rectangle. Legacy
one-level and nested folder export paths refuse this distinct metadata
profile rather than flattening it. Explicit flattened exports are separate.
The project-data profile is not mixed with folder profiles, and duplicating
exact tracks is disabled pending copy semantics.

This is an independently tested native data-only raster subset; no general
Photoshop/PSB host, arbitrary externally authored documents, browser render
parity, or expanded MCP coverage are claimed.

Approved quiet isolated native HTTP witness (exact disposable worktree only):

    CUT_STUDIO_QA_GUARDED_PSD_ORDINARY_EXACT_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_ordinary_exact_http

The independent synthetic 720p source uses mixed RAW/RLE layer planes, a
PackBits merged RGB stream, standard top-down records, zero-alpha authored
crop borders, and an 80-character track name. The native proof checks all
registered source pixels, save/reopen and a data-only opacity edit, canonical
raw export with separate binary parser, reimport of that edited output, and
malformed compression/refusal inventory invariance. It does not exercise a
browser UI or media playback.

### Standard RGB-only opaque background

The bottom full-canvas ordinary layer may now have exactly channels 0, 1
and 2, with no authored transparency channel. Its layer opacity must be
255. The importer materializes the implied all-255 alpha into the native
raster; existing RAW/PackBits plane and independently checked merged RGB
constraints remain. Canonical PSD export writes an explicit opaque alpha
channel. This retains exact pixel/opacity semantics, not the absence of
an alpha channel in the original wire record. Upper layers still require
all four channels, and cropped/fractionally opaque RGB-only backgrounds
are refused. Existing explicit-alpha behavior is unchanged.

Pure independent fixtures cover RAW, RLE and mixed RGB-only background
planes, full canonical re-export/re-read pixel equality, stored merged RGB,
and rejection of missing upper alpha, cropping, fractional base opacity
and inconsistent merged RGB. The native preview and malformed confirmed
import entry points were exercised without registration. Actual native HTTP,
Photoshop host and physical media acceptance remain unverified for this
new profile.

The existing guarded HTTP witness has a bounded extension: three independent
RGB-only background sources (RAW, PackBits, mixed) must pass read-only preview
without registry/project/output changes. **Only mixed** is confirmed and
registered in this witness, then saved/reopened, exported to explicit four
planes, and reimported. Its registered RGBA, alpha255, original source
planes, geometry, and recomputed merged RGB are independently checked.
Four malformed RGB-only cases (upper no-alpha, cropped base, fractional base,
wrong merged RGB) must refuse both preview and correct-digest confirmation
with persistent inventory unchanged. All previous acceptance cases remain.

This keeps the existing resource, loopback, wall, process ownership and
persistent inventory limits. RAW/RLE/mixed direct in-memory full read/write
proof is separate; the HTTP witness must not claim RAW and RLE confirmed
registration. Seven focused pure tests passed. Actual HTTP launch remains held
for a separately approved quiet window, and is not Adobe host verification.

### Exact ZIP and ZIP with prediction

Compression codes 2 (ZIP) and 3 (ZIP with 8-bit prediction) are now admitted
only when a layer plane is one complete size-bounded zlib member, or the
embedded merged RGB is one complete member containing all three planar RGB
scanline sequences. Prediction resets for each scanline, including plane
boundaries. The existing bounded RGB8 decoder requires the exact decoded
size, complete zlib termination, and neither unused nor unconsumed input.
Concatenated members, trailing bytes, corrupt checksum, raw DEFLATE,
truncation and over-expansion are refused. The existing 24 MiB file limit,
1 MP canvas limit, layer geometry, alpha/profile, hidden-pixel and exact
embedded composite checks are unchanged. No unsupported compression fallback,
additional execution, or host verification is introduced. Canonical export
remains RAW: it preserves pixel/opacity semantics, not the compression wire
representation.

Independent compact fixtures cover ZIP/ZIP-prediction/mixed layer planes,
RAW/RLE/ZIP/ZIP-prediction merged RGB, explicit/implicit opaque base alpha,
row and plane boundaries, exact raster and merged bytes after re-export and
re-read, and malformed preview/confirmed requests blocked before registration.
13 targeted Python tests (including prior RAW/RLE and RGB-only suites) passed.
The new compressed-file profile is source-tested only; actual guarded native
HTTP registration, browser rendering, Photoshop compatibility and MCP are
unverified.

The new ZIP profile has a separate proof selection on the existing guarded
native HTTP runner, with a **fresh** owned directory and the very same
idle/resource/inventory/time caps and process/loopback policy; the original
RAW/RLE/RGB-only proof remains the default, unmodified in scope. This avoids
combining two proofs into an oversized inventory or increasing wall time.

    CUT_STUDIO_QA_GUARDED_PSD_ORDINARY_EXACT_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_ordinary_exact_http --zip

Run only after separate fresh resource preflight and approval for this
fixed synthetic witness, not in parallel with heavy QA. Three independent
720p ZIP inputs (all ZIP, all predicted ZIP, all four layer compression
codes mixed) must pass read-only preview. **Only mixed** is confirmed and
registered; its embedded merged stream uses prediction. Independently
inspect actual input wire codes; check all 3,686,400 expanded PNG pixels,
1,267,200 authored raster pixels and 921,600 merged RGB pixels via
save/reopen and canonical RAW re-export/reimport, with the exact source
file and prior empty project unchanged. Eight malformed compressed inputs
must refuse both preview and correct-digest confirmation, and a wrong
digest must also refuse before publishing files. Proof schemas are mutually
exclusive; no browser, renderer, Adobe host, or MCP claims.

Six pure witness tests passed, with the three related product suites also
passing (19 tests total). No actual HTTP/runtime execution has been
performed for this new proof selection.

### Explicit one-hidden-layer visibility roundtrip

The default ordinary exact import and export still refuse hidden layers.
**Import exact PSD incl. one hidden layer** explicitly selects an alternative
bounded profile: exactly one upper source raster is hidden, the original
full-canvas opaque background and all other layers are visible, all 3–5 layer
bounds/opacities/channels/profile and no-RGB-under-zero-alpha constraints
remain unchanged. The import report warns that hidden source pixels are
recoverable and retained in the project. The include-hidden header must be
present in both the read-only preview and the digest-bound confirmed import;
the returned layer is muted, and native visibility controls can show it.

The exact PSD export control requires affirmative confirmation before exporting
one hidden ordinary layer. The request carries an explicit boolean
`includeHidden: true`; the default payload refuses muted tracks and cannot
read the hidden source pixels to export them. The output filename identifies
the included hidden layer; this is **not** a redacted sharing format. The
standard visibility flag excludes the hidden source from the independently
verified visible merged RGB while retaining its original cropped raster planes,
byte-opacity, bounds and ordering. After making the layer visible, the
original default ordinary exact export works again. More than one hidden
upper layer, hidden background, incompatible content, incorrect visible
merged RGB, malformed visibility flags and nonzero RGB under alpha0 refuse
rather than infer or flatten.

Compact independent wire fixtures, mocked native route/user controls and
existing native validator tests verify explicit inputs, refusal without
confirmation, exact source/merged data and preserved muted state.
Actual guarded native HTTP, Photoshop interoperability, browser rendering and
MCP use remain unverified at this source-only stage.

The hidden-layer profile has its own separate fixed synthetic proof selection:

    CUT_STUDIO_QA_GUARDED_PSD_ORDINARY_EXACT_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_ordinary_exact_http --hidden

Run only in a separately approved quiet window, with the existing idle,
resource, inventory, process-ownership, loopback, file-size and wall caps.
The test uses a fresh owned directory and one synthetic 720p source
with four top-down ordinary layers, one hidden upper raster. It checks
default preview/confirmation refusal without registration, explicit preview and
digest confirmation, expanded registered PNGs and exact native save/reopen,
default export refusal and explicit canonical RAW export/reimport against an
independent wire oracle. A separate saved project with the same layer shown
must return the all-visible default export. Six malformed hidden profiles
must refuse both preview and correct-digest confirmation. The original source,
prior project and already registered artifacts remain unchanged. This is
a separate proof schema, not a browser, renderer, MCP or Adobe host proof.
No actual guarded HTTP execution has been performed for this selection.
