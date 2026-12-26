# PST-03 partial: offline Premiere .prfpset inspection

Choose **Inspect PRFPSET** from the timeline. The file remains in the browser
and the report is read-only. It does not create an effect, install a preset,
modify a project, read another file, or contact a server.

The inspected subset is plain UTF-8 `PremiereData` v3 XML with bounded preset
bins and known item, filter and video-component object records. References
resolve only to numeric IDs **inside the same document**. Cyclic, duplicate,
missing, mismatched or nonnumeric references are rejected. DTDs, entities
declared in DTDs, stylesheets, other processing instructions, namespaces and
non-UTF-8/compressed files are not supported. Read limits include 512 KiB,
512 indexed objects, 32 presets, 96 filters, 256 parameters and 512 recognized
keyframes. The parser does not use opaque/private fields; safe editorial
labels are shown as text, not markup.

The report distinguishes recognized video component descriptions from
unsupported effect kinds. It shows the effect name/match name, bypass flag,
stored numeric timing-mode code, exact In/Out anchor tick strings, and
supported parameter labels, explicit units, numeric or point values. A
narrow scalar-keyframe layout reports exact stored ticks and numeric values
with approximate seconds. Interpolation/easing, timing codes and clip-relative
offsets are **not** inferred, point/keyframe variants may be reported as
unsupported, and no Premiere effect is recreated. The known start-value
placeholder in static params is not reported as a keyframe.

References: Adobe’s [effect preset timing explanation](https://helpx.adobe.com/sg/premiere/desktop/add-video-effects/apply-video-effects/create-effect-presets.html)
describes scale and in/out anchoring in the editor but does not specify a
complete on-disk contract. Adobe’s [TickTime API](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/ticktime)
and [DVATicks reference](https://developer.adobe.com/xmp/docs/xmp-namespaces/xmp-data-types/)
support the 254,016,000,000 ticks per second display conversion.

## Evidence

`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_premiere_preset_inspect_browser.cjs`
runs actual Mac Chrome on an isolated app. The synthetic fixture covers
recognized labels, scalar timing, explicit units and opaque field omission.
Malformed/oversized files, cycles, duplicate/wrong-type/nonnumeric refs, a plain DTD and
a benign processing instruction are rejected. Browser requests are empty during inspection,
and the saved project bytes are exactly unchanged.

Optional local fixture variables (external files are not vendored, installed
or applied):

- `CUT_STUDIO_ADOBE_PRFPSET` points to [Adobe's CEP sample of Effect Presets and Custom Items](https://github.com/Adobe-CEP/Samples/blob/master/TypeScript/PProPanel-vscode/payloads/Effect%20Presets%20and%20Custom%20Items.prfpset),
  SHA-256 `12d6bac5a56f081e2eafc0661ad58887d20c8483b623dd1dd755d71fa275d8f4`.
  It lists a single Spherize with Radius and Center of Sphere records.
- `CUT_STUDIO_ROTATION_PRFPSET` points to [the independently published Rotation Transition sample](https://github.com/Deep0902/Adobe-Premiere-Pro-Free-Rotation-Transition-Pre-set/blob/main/Rotation%20Transition%20-%20FREE%20PRESET.prfpset),
  SHA-256 `32912484d5c5e531f0801feeb7a42b1516239adcfe3ab9392e3664ad7922395f`.
  It lists eight presets and includes a verified rotation parameter whose two
  stored keys are at ticks 13370365008000 and 13432346496426 with values 90 and 0.

Both pinned fixtures passed. This is **inspection-only** PST-03 coverage;
application would need representative reference exports with single native
effects, independently measured parameter units, timing-mode encodings and
evaluated expected keyframe times/pixels at known target clip ranges.

## Native mapping review
Rechecked the exact pinned inputs before attempting application. Adobe CEP's
only effect is Spherize with Radius 0 and no explicit unit. Zero radius is
not a useful editable effect here, and Cut Studio's existing lens warp is
not the same Spherize implementation. The independently published rotation
presets omit UnitsString for the inspected rotation parameters, use stored
nonlinear handles with undocumented editor mapping, and couple Motion with
Opacity, Replicate, Gaussian Blur or Twirl. A single successful scalar
readout cannot establish effect output, easing, anchor mapping or stack
semantics. Both remain inspection-only; do not mark PST-03 complete.

## Read-only reference comparison (PST-03 partial)

After inspecting the first PRFPSET, choose **PRFPSET file to compare** to
compare a second separately selected file. Both remain local; neither is
installed, applied, rewritten, uploaded, or linked to project data. The
first successful comparison projection is cleared whenever the first picker
changes or the dialog closes, and stale asynchronous comparison results are
discarded. The original inspector and its MCP count-only schema remain
unchanged.

The reference comparison follows the known bounded v3 reference graph in
its original folder, preset, effect and parameter order. The path of a
shared reference points to its first occurrence, so re-numbered object IDs
can match but replacing shared definitions with separate objects is visible.
It compares recognized lexical numeric/point tokens, exact stored tick
strings, recorded timing code and anchor strings, explicit known labels and
units, bypass/time-varying flags, and all eight tokens of the existing
recognized scalar keyframe records. The last six numeric keyframe fields
are **uninterpreted**; comparison does not infer interpolation, easing or
units. Surrounding leaf/record whitespace and the optional trailing
keyframe separator are not compared, but decimal string differences that
round to identical JavaScript numbers remain visible. The comparison is
not a byte-for-byte XML comparison. It reports the total recorded-field
difference count and displays at most 64 differences using text nodes.

Unknown, unused or private objects/attributes/fields, unparsed encodings,
unsupported kinds and opaque effect data are counted, never copied into
reported differences. If the represented fields agree but unrepresented
content exists on either side, the result is **inconclusive**, not a match.
If the represented fields differ, the report still states whether any
unrepresented content exists. Even a match of the bounded recorded fields
is not a whole-preset-equivalence, host, units, timing mapping or effect
application claim. This is useful for comparing future measured host
reference files, but does not implement effect import/application, Adobe
independent `.prfpset` writing or host export.

`node --test qa/test_premiere_preset_reference.cjs` is a pure in-memory
source test for exact lexical and structural comparison, malformed graph
refusal, output cap, private-data omission, the original count-only schema,
and mounted asynchronous callbacks (baseline change, close, malformed
comparison). It does not open a browser, native host or actual source file.

### Separate fixed synthetic XML data-only witness (not yet run)

`qa/premiere_preset_reference_data_witness.py` is a separately reviewable,
explicitly opted-in data-only proof path. It pins the committed harmless
synthetic preset, the exact app inspector source bytes and the known local
ARM64 Node 23.11.0 executable. The prior count-only diagnostic XML decoder
predicate is unchanged; its AST is checked by a pure test. The runner reads
only those fixed source inputs using stable owner/file descriptors, constructs
six bounded comparisons and a malformed reference case from the checked-in
sample, and refuses two declaration variants before any worker. The fixed
source executes in-memory in a single child with only these synthetic data
objects on stdin, no dynamic import/eval, arbitrary file input, actual
browser, Adobe, host, media, project data, SDK or MCP. It checks the exact
independently declared complete comparison results, including raw decimal
precision, exact anchor and all keyframe tokens, unchanged represented fields
after object-ID renumbering, private/unknown inconclusive results, malformed
reference refusal and source/tool immutability. No OS sandbox or actual
browser XML DOM/host equivalence is asserted.

After separate review and approval, use the exact isolated checkout
`/private/tmp/cut-hidden-ffmpeg-integrated-195`, existing resource/idle gates,
fixed trusted CPython 3.13.3 `-I -S -B`, environment
`PATH=/usr/bin:/bin LC_ALL=C LANG=C CUT_STUDIO_QA_PRFPSET_REFERENCE_DATA=1`
and argument `--approve-fixed-prfpset-reference-data`. Source pins and
runtime path must remain unchanged; if the gate refuses, do not launch or
retry in the same wake. The normal regression suite runs only the pure
contract tests and never runs this witness.

### Explicit local MCP comparison approval (PST-03 remains partial)

The original `--approve-premiere-preset-diagnostic` remains unchanged. A
mutually exclusive local startup mode
`--approve-premiere-preset-reference STAGED_TOKEN PAIR_SHA256` makes only the
new `get_approved_premiere_preset_reference(approval_id)` comparison available
in addition to the normal read-only baseline. The operator stages a private
`mcp-media-import/<token>.json` file in the selected private data root, with
mode 0600 and an exact SHA-256 approval of the whole file. The closed pair
schema contains exactly `schema: "cut-studio-premiere-preset-reference-v1"`,
`beforeBase64` and `afterBase64` (canonical base64 encodings of each original
UTF-8 XML byte stream, at most 16 KiB each, pair at most 48 KiB). The tool takes
only its preapproved token, not a path or file value. Existing pinned owner,
file-descriptor, regular-file and byte-digest checks apply to the whole pair.
Both decoded files use the unchanged bounded XML tree decoder and the same
actual native JavaScript `compareTrees` engine as the local inspector.
Unsupported or private elements are counted, and agreement with unrepresented
content remains inconclusive. The MCP result deliberately removes every
recorded label, value, field path and object ID: it returns only status, total
recorded-field difference count and four coverage counts for each input, plus
explicit non-equivalence/non-application flags. The independent original
one-file count-only inspector and its arguments remain intact. This is a
read-only, partial source route, not verified SDK execution or a claim of
Premiere effect application, export, units, host or whole-preset equivalence.

Separate fixed synthetic MCP adapter data-only witness (not run):
`qa/premiere_preset_mcp_reference_data_witness.py` pins the existing product
pair/result source, fixed native adapter, static inspector, known harmless
synthetic XML and exact ARM64 Node executable. It projects only the pinned
product's pure pair-decoder/result functions in memory (no imports of MCP SDK
or data store), uses independently authored fixture differences and validates
the same bounded aggregate contract. The exact adapter's one known static
source require is substituted with the same pinned app source in memory, with
fixed `--reference` arguments and synthetic pair trees via stdin. No arbitrary
paths, source, real user files, effect or host are admitted. Six exact aggregate
results, a malformed graph refusal and four pair/declaration refusals before
launch are required, with exact source/tool pre/post identity. This verifies
shared data computation only, not actual operator staging, SDK, browser,
Premiere, effect application or operating-system containment. The normal
regression suite only runs pure mocked tests.

After separate review and approval, use the exact isolated checkout
`/private/tmp/cut-hidden-ffmpeg-integrated-195`, existing resource/idle gates,
fixed trusted CPython 3.13.3 `-I -S -B`, environment
`PATH=/usr/bin:/bin LC_ALL=C LANG=C CUT_STUDIO_QA_PRFPSET_MCP_REFERENCE_DATA=1`
and argument `--approve-fixed-prfpset-mcp-reference-data`. No guard bypass or
same-wake retry on resource deferral. No actual run is claimed here.
