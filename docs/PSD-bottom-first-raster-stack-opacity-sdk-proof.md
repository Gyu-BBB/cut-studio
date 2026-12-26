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

## Actual hosted execution receipt

The exact held witness `e73d7723902d5752e894c2439729ae4e560ee18e`
subsequently succeeded on the disposable ARM runner:
[run 51929358069, job 160554608447](https://github.com/Gyu-BBB/cut-studio/actions/runs/51929358069/job/160554608447).

The bounded aggregate reported official psd-tools 1.29.0, 620 wheel files,
47 native ELFs and all kernel guard checks true. Five cases (maximum eight
layers) passed exact source planes, opacity bytes and cached merged RGB
against the independent rational oracle. The all255 writer byte-identity
check passed all five cases, and the five previous full-opacity external
SDK cases again passed exact forced recomposition. Seven unsupported cases
were refused.

The new partial-opacity forced independent compositor was **not exact**
for four of the five cases. In the frozen case order above, the differing
RGB sample counts were 0, 90, 105, 87 and 111 of 189 per case, with maximum
byte deltas 0, 1, 1, 1 and 1 respectively. Overall, one of five cases was
exact; 393 of 945 RGB samples differed and the maximum byte delta was one.
These are measured differences against the exact rational cached-preview
contract, not a relaxed equality threshold or approximate host parity.
No product quantization was changed to match the SDK.

The actual receipt marked Photoshop host, browser, color fidelity, HTTP,
Mac profile, MCP and QA completion false. All claims remain limited to
the tested synthetic normal opaque-base/binary-alpha profile; no native
Photoshop compatibility, broader PSD semantics, actual browser/HTTP/MCP
flow, or full XCH09 completion is established.
