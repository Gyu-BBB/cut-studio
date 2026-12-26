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
