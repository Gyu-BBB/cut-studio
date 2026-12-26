# XCH-12: distinct typed paired-stereo witness (held source-only)

Separate branch `feature/aaf-typed-stereo-linux-proof-199`, based on exact
successful earlier disposable mono proof commit
`eff28f48243341654b6cac2c73ce9c64546568e3` (v0.191 product pins). The previous
mono branch and source files are unchanged. The new workflow is byte-identical
to the successful workflow except name, branch, private stage directory, stage
entry and witness entry. Same official OCI Python 3.13.17 ARM64 platform
digest, exact official pure pyaaf2 1.7.1 wheel length/SHA256 and 36-file
selected closure/RECORD checks, no pip or dependency install. Stage additionally
pins the exact unchanged Linux isolation module and new witness bytes.
Same read-only OCI, network none, no capabilities, nonroot PID1, single
process, 512MiB memory, one CPU, 32MiB private scratch/noexec, 120s wall.
Same exact proven Landlock/seccomp controls and kernel negative controls
before any SDK import. No weaker or fallback path.

## New substantive typed scope

Independently author seven actual typed mobs: one composition with exactly
Picture / L / R / Timecode slots, independent picture master/source (35-frame
offline descriptor), and two distinct dual-mono PCM source/master pairs.
Sources are 24-bit 48000 samples and 16-bit 57600 samples at exactly 48kHz,
two mono PCMDescriptors each, exact LinkedSlotID, length, rate, channels,
block align, bytes/s and physical routing. No essence or source file embeds,
no URL/locator or external media. Picture has two cuts; paired audio has
four cuts alternating both pairs with independent leading and intercut gaps.
All source cuts have positive head/tail handles. Composition is 25fps, 24
frames, non-drop timecode origin 375.

Reopen through independent typed oracle: inspect every picture/paired cut,
gap, cursor, source/master/slot identity and typed exact PCM fields; require
both channel lanes to share the same two distinct master/source identities
in identical first-use and reuse order, distinct picture identities, and
exact nonzero composition clock. Actual product inspector must agree on all
normalized source totals/bit depths/cuts and timecode. Actual product writer
then exports changed picture source start and changed audio cut timing/source
starts, preserving exact paired source structure (not original generated
MobIDs across exports). Reopen edited AAF through both independent and
product oracles again. Original fixture must remain byte-identical.

21 separate actual typed unsupported cases are required to serialize,
reopen and expose exact authored state before refusal by product inspector:
11 scalar PCM descriptor fields (boolean Locked; signed AudioRefLevel and
DialNorm; integer SequenceOffset, version, format, points/peak, block size,
peak channels, peak frames and peak position); MultipleDescriptor LinkedSlotID;
incorrect PCM LinkedSlotID and channel count; wrong physical route on right
record, master and source slots; paired record/master/source marks; right
cut source-start asymmetry. No invented malformed binary bytes, unsupported
strong-reference object, peak data stream, or arbitrary property name.
Exact property types are in official pyaaf2 1.7.1 classdefinitions and
Boolean decoder.

All fixture files are exact owned scratch files, each <=4MiB; mutate one
copy at a time; no user media or source-path lookup. Each refusal requires
actual typed serialization/reopen and container structural bounds, then the
explicit product offline error. Any failed setup stops; no fake or graph-only
substitute and no relaxation.

## Claims and status

This covers a distinct actual typed mixed-PCM paired-source metadata route
if the future disposable CI passes. It does not verify source media import/
relink, output audio media, Adobe/Avid host compatibility, Mac native worker,
HTTP/MCP or full XCH-12 completion. No product implementation change.
Pure tests check exact pins, unchanged workflow isolation, fixed valid/invalid
row plans and exact mutation matrix without SDK import, package download,
typed runtime or container. No actual success claim before reviewed hosted
execution.

Official pyaaf2 model source:
https://github.com/markreidvfx/pyaaf2/blob/v1.7.1/src/aaf2/model/classdefs.py
https://github.com/markreidvfx/pyaaf2/blob/v1.7.1/src/aaf2/types.py
