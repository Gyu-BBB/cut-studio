# Fixed external PSD SDK verification candidate — source only

Separate disposable Linux ARM64 branch derived from exact accepted binary-alpha developer commit 9cec818383fe45332a5d6ecceea8fc16ac1709db. Neither the app nor its production Mac worker is changed. No wheel payload has been acquired, no container built or run, no SDK imported and no GitHub push made for this source review.

Official metadata:
* [psd-tools 1.29.0](https://pypi.org/pypi/psd-tools/1.29.0/json), 912918-byte ARM64 CP313 ABI3 glibc wheel; requirements attrs>=23, Pillow>=10.3, numpy>=1.22. No composite extra.
* [attrs 26.1.0](https://pypi.org/pypi/attrs/26.1.0/json), 67548-byte universal pure Python wheel.
* [Pillow 13.0.0](https://pypi.org/pypi/Pillow/13.0.0/json), 6515908-byte CP313 ARM64 glibc2.27/2.28 wheel.
* [NumPy 2.5.5](https://pypi.org/pypi/numpy/2.5.5/json), 15278148-byte CP313 ARM64 glibc2.27/2.28 wheel.

All three dependencies have no mandatory further dependency according to official version JSON. Exact file URLs, byte sizes and complete SHA256 digests are in the workflow and static wheel plan. This is content-addressed provenance, not independently signed attestation. Earlier successful AAF disposable proof used the exact same [official OCI CPython 3.13.17 ARM64 image](https://hub.docker.com/layers/library/python/3.13.17-slim-bookworm/images/sha256-608b27b2db85abf38d81685085cd1166a5ed7ada66549f0dfe53a75bb830cd5d) and unchanged Landlock/seccomp negative controls.

Static stage verifies all wheel RECORD rows and SHA before selecting source, stubs, native shared-object files and distribution metadata/license records. No pip, entrypoints, compiler, site hooks, tests, user paths or runtime acquisition. Wheel ELF files must have exact ARM64 ELF64 little-endian DYN ABI, no PT_INTERP or writable-executable segments, no text relocations, bounded dynamic sections and only exact relative in-wheel RPATHs with pinned native dependency closure or named system libraries from immutable OCI. Before SDK import the container repeats all staged byte identities, native dependency closure and system ELF identity checks. All kernel negative controls from prior actual AAF proof remain byte-identical. Docker uses nonroot PID1, no network, read-only root and bind directories, no capabilities, no-new-privileges, one process, 512MB and fixed one-thread environment. If a native library or platform layout cannot operate within these exact guards, this proof fails; do not expand allowed directories, threading or executable privileges.

Fixed synthetic product outputs:
1. Binary-alpha 8x6 identity-placed embedded PNG smart object, 12 transparent zero-RGB pixels, 36 visible pixels.
2. Same-sized fully opaque smart object for legacy comparison.
3. Ordinary two-layer fully opaque 8x6 PSD with distinct bottom and upper pixel fields.

Actual unmodified product smart writer and ordinary raster writer receive independently authored deterministic pixels. At the test boundary only, generate a LittleCMS sRGB fixture through Pillow and inject it as the profile provider instead of Apple's local system profile; bind its exact bytes within the run. No Apple profile read or redistribution, no color-conversion or production Mac profile identity claim. Verify exact profile resource bytes and exact embedded PNG bytes/decoded RGBA. Through [psd-tools SmartObject](https://psd-tools.readthedocs.io/en/latest/reference/psd_tools.api.smart_object.html) check embedded data only (no external or alias targets). [psd-tools layer topil](https://psd-tools.readthedocs.io/en/latest/reference/psd_tools.api.layers.html) checks each cached raw R/G/B/transparency plane, layer names, bounds, opacity, visibility. Independent merged preview decoded bytes and ordinary layer order must match expected source pixels. SDK's own docs do not promise editing/rerendering of smart content. No partial-alpha restoration, dynamic effect, real Photoshop host, color fidelity, Mac worker, UI/HTTP/MCP or overall QA completion is claimed. If PSD parser returns something different, record the mismatch rather than changing the product fixture or oracle to obtain a pass.

Source-only static tests: module SHA closure, path filtering, native closure refusal, unchanged guard SHA and confinement ordering. Actual wheel internal inventory/native closure and parser behavior remain unverified pending reviewed execution.

## Exact observed archive correction after first hosted failure

Run 51914253770/job 160506352413 stopped in the static ZIP member predicate, before container setup. Disposable cloud-only byte inspection independently acquired the four already pinned immutable wheels in memory, verified their exact total sizes and SHA256, and validated every regular member's original RECORD row size and digest. No extraction, package installation, SDK import, native execution or local Mac download occurred. Exactly 7, 0, 5 and 118 ZIP directory declarations occurred in psd-tools, attrs, Pillow and NumPy respectively (74, 35, 139 and 924 regular RECORD rows). Every declaration had Unix creator 3, mode 040755, no flags, zero uncompressed/compressed size and CRC, STORE compression, safe slash-terminated name, and no RECORD row. Source now checks exact count and sorted ASCII slash-terminated name SHA for each immutable wheel, refuses every other directory declaration and does not read or extract any directory declaration; stage directories are derived only from validated regular file paths. No file/member-size/RECORD/path limit is relaxed.

The exact byte inspection also parsed all 47 selected native ELF shared objects (psd-tools 1, Pillow 26, NumPy 20) using the original static parser, with one deterministic header difference: Pillow member `pillow.libs/libXau-7926f62a.so.6.0.0`, 134585 bytes, SHA256 53d2e589ef6bc08f5ad0d68ffe6cbd6195c6aff861a7a71a4866ca419271d318, ET_DYN ARM64 entry value 3888. Its entry is within a file-backed executable non-writable load segment, no PT_INTERP, no W+X segment or text relocation. The [ELF header specification](https://gabi.xinuos.com/elf/02-eheader.html) distinguishes shared objects from executable objects and defines e_entry; [program header semantics](https://gabi.xinuos.com/elf/07-pheader.html) define segment bounds and access. A read-only exact-member-only diagnostic using that entry value passed all remaining original header checks; the original aggregate dependency/RPATH closure then passed with all 47 native objects. The source exception is restricted to that exact wheel member path, full byte hash, size, entry and segment predicate; all other nonzero entries remain refused. Both pre-stage and post-mount checks apply this predicate; kernel and OCI restrictions, including no direct process execution, are unchanged. No general ELF relaxation or any new allowed library/path was introduced.

The cloud inspection is static archive/native-header evidence, not an SDK or product acceptance run. Actual PSD parser behavior, system library resolution inside the exact container, and XCH-09/10 remain unverified.

## Actual independent parser interoperability defect and source correction

Run 51915119477/job 160509100060, exact previous commit fadcd61ee65e40b89183bb5f831ac108e0626163, reached the actual pinned external SDK after successful wheel/ELF/container guarded staging. The parser reported `Invalid signature (b'\\x008BI')` then `Smart object data not found`. It is a product wire defect rather than proof completion.

Independent grammar arithmetic and the exact product bytes identify the defect: old PlLd raw payload is 479 bytes and SoLd is 1247 bytes. The old writer declares these odd lengths and puts a zero *outside* each declared payload. The parser reads layer tagged blocks by the declared payload length without external padding, then sees the leading zero before the next 8BIM: the observed signature exactly. With PlLd present but SoLd unread, its smart-object ID is absent and the global linked record cannot be matched. The [official Adobe additional layer information framing](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/) requires an even length; the independent [layer record reader/writer](https://psd-tools.readthedocs.io/en/latest/_modules/psd_tools/psd/layer_and_mask.html), [tagged-block writer](https://psd-tools.readthedocs.io/en/latest/_modules/psd_tools/psd/tagged_blocks.html), [linked-layer framing](https://psd-tools.readthedocs.io/en/latest/_modules/psd_tools/psd/linked_layer.html), and [smart lookup](https://psd-tools.readthedocs.io/en/latest/_modules/psd_tools/api/smart_object.html) establish the precise independent framing and lookup behavior.

Feature commit 9b5a1376990bb0ef6c4735a99ae52cbd645c51b5 includes the zero alignment bytes *inside* the PlLd and SoLd declared payloads (480 and 1248 bytes). The linked-item 64-bit size stays raw and exact; up to three zero alignment bytes after the item are contained in the enclosing lnk2 payload. Outer lnk2 is 4-byte-aligned. Existing reader is unchanged and accepts previous old authored files as before. No change to PNG, pixel planes, alpha, IDs, descriptor fields, strict rejection policy or independent external oracle. Pure byte-wire tests prove old signature misalignment, canonical adjacent signature, exact raw/padded payload contents, old/new opaque and binary-alpha reader equivalence, all four inner-padding lengths and refusal of changed nonzero padding and existing malformed variants. The independent local expected-byte oracle now specifically requires canonical padded export while retaining legacy input as its reference. The exact product writer hash is updated in the CI closure; every other source pin, all kernel/OCI/SDK and external witness code is unchanged. No actual parser rerun or host compatibility acceptance was performed for this source-only correction.

## Explicit bottom-first pair source correction (held)

The actual later independent parser discovered a second, separate product
wire issue: the legacy ordinary writer reverses native bottom-up layers and
emits top-first records while pinned psd-tools 1.29.0 traverses the decoded
record order bottom-to-top, painting later records above earlier records.
Do not alter the independent oracle's `[base, top]` order or silently change
the historical default. Product candidate `84c4694aa145cec7f4c37cbd6a9f9fb706c57a1b`
adds the explicitly named `bottom-first-pair-v1` native import/export API.
Only exact full-canvas normal opaque base plus opaque/binary upper, optionally
with exact embedded smart PNG. Legacy writer and readers are unchanged;
source indexes are returned by import. See `docs/PSD-bottom-first-pair.md`.

This separate branch extends the *same* pinned dependency set and kernel
confinement without new wheels or permissions. The independent external
oracle retains `[Proof base, Proof top]`, original per-plane bytes and
embedded PNG checks, uses contrasting base/upper fields, and checks four
explicit pair exports (ordinary/smart crossed with opaque/binary upper).
In addition to the cached merged preview equality, every pair must match an
independent source-over reference through `doc.composite(ignore_preview=True,
apply_icc=False)`. This is independent composition of cached smart raster
planes, not a dynamic embedded source rerender or Photoshop host test. The
original two single-smart proofs remain unchanged. No SDK or product CI
execution has yet occurred on this candidate. If the already pinned SDK
cannot composite under the same guard/dependency set, record the refusal;
no extra dependencies or guard relaxation is authorized by this source edit.

Source peer review found that the initial project-export route could never
admit a native canvas (minimum native canvas 720x720, exact pair source cap
512x512). The corrected route explicitly selects two owner-local registered
PNG assets, not a native project canvas. It uses the server's actual bounded
nofollow owner metadata validation, fixed canonical asset filenames, exact
source bytes, and a selection+source SHA-bound read-only preview before
confirmed export. Pure dispatch integration exercises actual metadata
validation on a private synthetic media directory, including wrong/stale
consent, altered selection and symlink refusals, and checks zero source changes.
The external SDK fixture and independent expected stacking/composition oracle
are byte-unchanged. No browser, real HTTP, native project editing or actual
external SDK run is claimed by this correction.
