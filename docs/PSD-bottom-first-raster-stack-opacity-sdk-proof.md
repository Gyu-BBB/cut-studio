# Held official external opacity-stack SDK witness

Separate branch `feature/psd-opacity-stack-sdk-206`, exact product base
`a548e2a0684dce4f8222e0a0bf7d26b8dadae5d5`. No product changes. Stage
and workflow differ from the previously successful `e7086cb7` full-opacity
proof only in exact names/branch, stage hash and 19 product/6 helper pins.
Identical four official wheel identities, 620 selected files/47 native
ELFs, RECORD, dependency and startup checks, exact immutable ARM64 OCI
image, same Landlock/seccomp/PID1/nonroot/read-only/network-none guards.
No secrets, source builds, media outputs, user files, artifacts, fallback
or installed Mac runtime. No changes to existing runtime/app.

After same kernel negatives and byte inventory checks, the fixed external
psd-tools 1.29.0 oracle uses independently generated synthetic 9x7 source
planes and test-only LittleCMS sRGB ICC. Five exact opacity stacks are
predeclared (2/2/3/5/8 layers):
`[255,0]`, `[255,128]`, `[255,1,254]`, `[255,0,255,127,83]`,
`[255,1,254,73,0,255,129,83]`. Exact normal blend, visible state,
ordered Unicode names, original R/G/B/alpha planes and all opacity bytes
must be independently read back by SDK. Cached merged RGB must match
the independent exact-rational reverse visibility-weight oracle, not a
product-generated expected image. The forced independent
`composite(ignore_preview=True,apply_icc=False)` output must have correct
dimensions and opaque alpha, but may quantize RGB differently. A closed
aggregate reports every fixed case, RGB sample count, different sample
count, maximum byte delta and exact/nonexact, plus exact-case count and
maximum delta over all five. A nonexact observation is never described
as exact; it is a measured discrepancy, not a relaxed source-plane,
opacity-byte or cached-preview requirement. No product changes to match
SDK rounding, no tolerance claim or host inference.

Each opacity case also requires all255 writer output byte-identical to the
unchanged prior writer. The previous independently pinned full-opacity
SDK oracle is rerun for all five original cases, with exact forced
compositing required, never weakened to observational metrics. Seven
unsupported base/opacity/source-alpha/hidden-RGB/all-transparent cases
must refuse rather than emit output. Only aggregate JSON reported after
all hard checks; no per-pixel content or media persisted. Source-only
candidate, not an execution receipt. Actual Photoshop host, Mac ICC and
color fidelity, UI, HTTP, MCP, external profile semantics, and full
XCH09/QA completion remain unverified.
