# Held disposable hosted Gorilla independent-decoder diagnostic

Source-only feasibility plan. No wheel or image/annotation payload was fetched,
no model/code ran, no local user Mac data or existing receipt store is used,
and no CI or push was triggered. A distinct hosted proof must be reviewed and
explicitly authorized before implementation execution. It cannot substitute
for native Mac product, copied-FFmpeg, canonical labels or entire MSK-05 QA.

## Inputs and bounded scope

Use the already frozen 26,856-byte metadata-only manifest, SHA256
`8739503096c2b0dce745eb0757a9b93b09ed5898ac62108d10cafc4fd809deb9`, from
immutable author dataset revision `4410ffa44954c97476dbc6105422b519ada08162`.
Source: GorillaWatch, Gorilla-SPAC-MoT, <https://huggingface.co/datasets/gorilla-watch/Gorilla-SPAC-MoT>,
CC-BY-4.0 (<https://creativecommons.org/licenses/by/4.0/>); cite creators
Schall et al. and the [WACV 2026 paper](https://openaccess.thecvf.com/content/WACV2026/papers/Schall_GorillaWatch_An_Automated_System_for_In-the-Wild_Gorilla_Re-Identification_and_Population_Monitoring_WACV_2026_paper.pdf)
in source manifest attribution and aggregate report. No redistribution of
dataset media or labels. The metadata manifest has exact ten IDs, literal
public paths and Git blob/SHA256/size declarations; validate its previously
pinned schema and digest before accessing any listed object. No user paths,
private owner data, signed CDN tokens, API token or authorization headers.
If the exact manifest cannot be supplied as a reviewed static public
metadata-only repo file, hold rather than dynamically discover new items.

Sequence order remains all four Easy and six earliest Hard camera groups:
`R035_20221113_068`, `R035_20230210_174`, `R106_20220925_460`,
`Trc143_20220815_023`, `R018_20220808_113`, `R019_20220705_061`,
`R103_20230101_080`, `R105_20230122_268`, `R108_20230214_330`,
`R118_20220104_154`. Per case 12 preselected JPEGs at source frames
`[1,5,9,14,18,22,26,30,34,39,43,47]`, ordinary `gt.txt` and `seqinfo.ini`.
120 JPEGs plus 20 text records exactly; total 138,953,609 bytes after all
payloads are counted, max each case 18 MiB, max each file 4 MiB. No entire
sequence, wildcard listing/fetch, alternate URL, other models, archive,
cache reuse or substitute case. Separate online ingestion from offline native
image decoding/measurement; explicit statuses for each frozen row in order.

## Prospective official decoder and environment

Previously successful disposable GitHub `macos-26` ARM64 runner pattern:
exact cached CPython 3.13.17, checkout action commit
`11bd71901bbe5b1630ceea73d27597364c9af683`, read-only `contents` permission,
`persist-credentials: false`, no user Mac runtime/access, exact unique proof
branch push-only trigger, no PR/fork/cloud secrets input or untrusted event
parameters. No actual execution here. Use a distinctive branch-specific job
with a workflow concurrency group and fixed five groups of two cases each,
maximum two matrix jobs in parallel, 15-minute timeout per job, and 480-second
online deadline per group. Disable cache and all artifacts. Owner-private disposable runner scratch (0700; files0600),
env empty except minimal trusted PATH/HOME/TMPDIR/locale. No user home data,
no inherited credentials or broad network from decoder. On normal admission
case refusal and normal evaluation completion, verified case files are
removed within the exact private case directory; normal evaluation verifies
its data directory is empty. Fatal exceptions/cancellation may bypass that
cleanup: no verified deletion in those cases beyond the disposable runner
environment teardown. Wheel/venv remain private to the disposable job and
are not uploaded or cached.

Official PyPI JSON metadata fetched read-only at
<https://pypi.org/pypi/pillow/12.2.0/json>. Selected binary (not downloaded):
`pillow-12.2.0-cp313-cp313-macosx_11_0_arm64.whl`, exactly 4,695,402 bytes,
SHA256 `56b25336f502b6ed02e889f4ece894a72612fe885889a6e8c4c80239ff6e5f5f`,
non-yanked, MIT-CMU, no mandatory deps (all requires_dist entries are extras).
Exact official URL:
<https://files.pythonhosted.org/packages/71/43/905a14a8b17fdb1ccb58d282454490662d2cb89a6bfec26af6d3520da5ec/pillow-12.2.0-cp313-cp313-macosx_11_0_arm64.whl>.
Wheel ingest is a separate closed URL HTTPS, max-size exact, no redirects,
check exact length and SHA256. Offline `pip --isolated ... --no-index
--no-deps --only-binary=:all: --require-hashes` from exact staged wheel,
plus `pip check`, under proven macOS `(version 1)(allow default)(deny network*)`
profile, no inherited credentials. Require actual Python/Pillow/architecture
versions and JPEG decoder availability; never fallback or install latest.
This profile denies network but is NOT a comprehensive OS filesystem/process
containment certificate. Disposable runner contains only reviewed repo and
private scratch, not the user's Mac. Prefer additional proven literal read
rights if feasible; if sandbox unavailable, stop.

## Separate implementation plan (not written or run)

1. Source-review pure manifest parse independently of existing local path and
   owner guard code. Extract only literal manifest schema/size/hash and endpoint
   rules, never bind local absolute paths or admit broader destinations.
   Fixed official HTTPS resolve endpoints, exactly one redirect allowed with
   linked-size equals manifest; image CDN host set limited to prior reviewed
   literals, label/seqinfo only exact immutable relative cache path. Preserve
   signed query only privately, never emit. Stream each fixed body to exclusive
   file while enforcing size, SHA256 for JPEG and Git blob SHA1 for text (also
   record SHA256 for text). Verify no extra byte, no compression, deadline,
   no automatic retries. Cap per-socket 10s, global online deadline, fixed
   aggregate count/bytes; no archive, no credentials. Stop a case on any
   mismatch; no partial case accepted. Other fixed cases may be scored if
   global bounds permit, but failures remain in all-ten denominator.
   Atomic case receipt binds manifest/revision/case/14 records, no raw
   paths/query. Never treat incomplete case as admitted.
2. Before offline evaluation reopen exact receipt/inventory with nofollow
   descriptor path, stable device/inode/mode/size/nlink/mtime/ctime and named
   entry checks (exclude atime), exact file hashes and total, pin all 12 input
   SHA256 to manifest and text Git blob identity. No extraction or open-other
   path. Verify all JPEGs with unchanged source-reviewed bounded marker parser
   (1920x1080, 8-bit, 1/3 components, recognized JFIF/Adobe markers only,
   no EXIF/XMP/MPF or unrecognized orientation, no trailing bytes), and
   strict MOT9/seqinfo, exact 25fps. Reject any discrepancy. No sample
   resizing to rescue unsupported labels, metadata or geometry.
3. Pillow independent decode uses `Image.open(io.BytesIO(payload),formats=['JPEG'])`,
   `format=='JPEG'`, `size==(1920,1080)`, mode exactly `L` or `RGB`, single
   image, keep decompression-bomb protection and `LOAD_TRUNCATED_IMAGES=False`,
   `load()` then `convert('L').resize((144,96), Image.Resampling.BOX,
   reducing_gap=None).tobytes()`. Do not apply orientation/exif transpose.
   Explicit ITU-R 601-2 grayscale then BOX downsampling (Pillow docs
   <https://pillow.readthedocs.io/en/stable/reference/Image.html>), different
   rounding/color range/order than FFmpeg (not assumed bit-identical). Each
   output exactly 13,824 bytes; 12 = 165,888 bytes, fixed 6fps nominal
   timestamps assigned from manifest order, source time `(frame-1)/25`.
   Independently repeat same pinned Pillow decode of each exact source and
   compare per-frame and aggregate SHA256; this is determinism evidence only,
   **not independent FFmpeg framehash or actual PTS**. No decoded image/key
   data in logs or files outside private memory; do not equate to first-case
   local FFmpeg pins. Keep both algorithm variants on identical Pillow bytes.
4. Freeze annotation target from frame1 alone using prior rule smallest
   positive valid conf=1 track ID; duplicate frame/track refuse, no seed from
   later rows. Both plausible origins subtract 0/1 only from x,y, same extent,
   require in-frame geometry in both; report refusal/non-evaluable distinctly.
   Class/visibility uninterpreted, missing/invalid row unavailable, not
   occluded. Use pinned unchanged baseline `e427307a96deb531dce0d6b40bf9c817cec642400c9562ed2fd09a9203dc96d2`
   and phase translation `d4aca28cae52abbf19b91eb2ec2c2a7d5ec58c2a6cf8a4d4cb2682f39e584f86`
   source blobs, copied from reviewed product/fixture Git only and rehashed.
   Execute exact source with same strict one-call in-memory decoder injection
   as local dual-origin diagnostic (no real subprocess). Run all four tracker
   variants per case before reading future labels for scoring, preserve raw
   aggregate and repeat hash checks. Freeze fixed 144x96 grid, nominal 6fps,
   12 output key times k/12, original 320x180 comparison scale, same eight
   decimal key rounding, native min5% extent, IoU>=.65 and center<=10px.
   Per origin minimum seed/native IoU median and maximum center, then worse
   origin summary minimum median IoU, maximum center and union missed or
   unavailable indices. No favorable origin/label/threshold selection,
   no target substitutions, no phase-improvement claim unless actual paired
   results warrant it. Keep all ten statuses including Hard refusals,
   deferred/no data and geometry failures; aggregate no cherry-picking.
5. Recheck exact source, wheel, input hashes and inventory at end; write no
   media, annotation, target IDs, coordinate or raw key log. Emit only closed
   JSON statuses, counts/hash evidence, aggregate score and public case IDs,
   attribution, fixed decoder description, boolean false nativeMac/FFmpeg/
   canonicalOrigin/visibility/occlusion/UI/MCP/continuousTracking/fullMSK05.
   No artifact uploads, no network on evaluation step, no media retention,
   exact normal case-file cleanup, not a fatal/cancellation cleanup guarantee;
   job log failure contains only allowlisted
   stage/reason, never traceback/path/URL/query or decoded values. No app
   release or workbook completion solely for a successful diagnostic.

## Preconditions before actual hosted execution

Implement in separate source branch from the then-current public baseline;
no local fixture branch import or live checkout changes. Source-only pure
mock tests must first cover exact manifest all 10 order/total, malformed
record/member/URL redirects, content-length/digest mismatch and caps, immutable
receipt and nofollow mutation, offline decoder format/mode/size/truncation
rejections, smallest valid frame1 selection and invalid future labels,
unchanged scoring/union/refusal, all-ten status completeness and no log
secrets. No real wheel or JPEG invocation in these pure tests. Independent
review of source/workflow, exact pins and actual network/runner scope required
before any push. Confirm hosted runner still has exact cached Python and
sandbox execution capability at actual job, no alternate fallback.

Feasible separate risk- and scope-bounded sampled algorithm diagnostic, not
an actual result. The current local first-case success and second-case CPU
deferral remain unchanged. Source-only plan adds no completion or MCP status.
