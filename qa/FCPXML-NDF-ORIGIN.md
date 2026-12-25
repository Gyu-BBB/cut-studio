# Explicit native FCPXML NDF sequence-origin preservation

FCPXML's record clock (`sequence tcStart`) is distinct from clip source
time and the relative editor timeline. Earlier FCPXML import deliberately
rebased record offsets to zero; its ordinary export emits tcStart=0.
The separate bilingual **Final Cut cuts + NDF origin** import/export
actions preserve the nonzero integer sequence origin. The ordinary
import/export actions and existing MCP timing-only output keep their
historical behavior. Connected WAV may use the separate **Final Cut
cuts + WAV + NDF origin** export action under its existing limitations.

Import explicitly supplies `preserveNdfOrigin: true`. A nonzero origin
is accepted only for the native 24/25/30fps NDF composition clock,
nonnegative, exact frame-aligned and within the same 24-hour day.
No dropping or rounding of the requested origin is allowed. The
existing `aafTimecode: {fps,startFrame}` project representation is reused
because it already models the exact generic nonzero NDF composition
origin for FCP7 XML as well as AAF; it does not imply that the imported
document is AAF or that media format conversion occurred. A zero
origin needs no marker. The native validator must return exactly the
same clock marker on save/reopen.

The separate native origin export routes
`/api/exchange/fcpxml/export-origin` and
`/api/exchange/fcpxml/export-origin-with-wav` use the existing
FCP7 XML origin validity/24-hour check. The sequence tcStart and
primary-spine record cut/gap offsets shift by the saved origin.
Sequence duration, source trims, project-relative timeline, and
connected WAV anchor offsets (the parent *source* clock) do not shift.
Other editing losses and existing inspection/source selection policies
are unchanged. No automatic metadata or clip-label reconstruction,
fractional/drop-frame support, or physical source identity claim.

21 focused pure tests passed across FCPXML import, export, connected WAV,
and new origin cases. Independently authored one-hour fixture retains
its native integer marker, exact relative cut geometry, actual native
validator JSON save/reopen, canonical source/gap offsets on re-export,
and separate WAV anchor/source geometry. Wrong rate, negative origin,
day overflow, invalid marker and lost validator marker refuse. Default
import rebase and legacy serializer zero-origin output remain unchanged.
No actual media probe, native HTTP/browser/app or Final Cut/Adobe host
was launched; all media metadata was synthetic.


## Matching read-only preflight and independent acceptance contract

Preflight explicitly selects the same native serializer as the export:
`fcpxml-with-wav`, `fcpxml-origin`, or `fcpxml-origin-with-wav`.
The old `fcpxml` default request/response and legacy native rejection of a
saved nonzero origin are unchanged. The two WAV preflights report connected
WAV cut count; warnings retain the existing omission categories. No XML,
media URI or new file is returned. The bilingual format choices are separate
from export and do not imply an actual host compatibility test.

Fixed independent fixture `fixtures/fcpxml-ndf-origin-proof.fcpxml` is a
data-only specification, not runnable media or a launch instruction.
It uses synthetic named asset references, 25fps NDF record origin 90000
(01:00:00:00), 50 relative frames, leading gap 3, first picture trim 7
length 19, gap 11, second picture trim 53 length 17. A connected stereo
48 kHz PCM16 WAV has record position 6, source trim 8, length 6 frames
(11520 samples), parent source-clock anchor 10/25s. Independent
fixture probe declarations are 1280x720 progressive square-pixel 25fps
100-frame video and 48000-sample PCM16 stereo. Pure tests exercise the real
native validator and export dispatcher but substitute **all** asset/probe
reads with those fixed metadata declarations; they validate exact clocks,
JSON save/reopen projection, export warning scope, reimport, wrong-probe
and day-overflow refusal, and unchanged input object.

Actual native acceptance remains pending. The checked-in FCP7 NDF
metadata-only runner is not a proof lane for FCPXML's FFprobe call;
no separate previously approved exact media-byte and FFprobe binary pin
for this fixture was established from tracked evidence. A future separately
approved actual run must use only fixed prior-authorized generated media,
verify their bytes and exact FFprobe path/hash, verify actual source metadata
against the declared contract, perform the selected HTTP preflight/import/
save/reopen/re-export routes in exclusively owned scratch, compare source and
project inventories before/after, refuse mismatches, and use existing resource,
network, executable and owned-cleanup constraints. No broader guard or
automatic launch was added; metadata fixtures do not establish physical
source identity, actual media read or Final Cut/Adobe host compatibility.

A nonzero-origin handoff must refuse a coexisting authored AAF source
identity: the FCPXML local URL format does not preserve those IDs. Both
origin-preserving native export and preflight refuse the raw pair of
markers before validation/asset lookup (validation can drop a binding
to an unavailable source), while the direct serializer refuses the
validated binding before probe or I/O. Existing ordinary zero-origin
output is unchanged.

## Measured source and adopted native data evidence (separate prior candidate)

The separately authorized explicit Rec.709 coded/container source generation
passed the exact prepared fixture in the prior FCPXML candidate. Its retained
synthetic byte pins are locked in the read-only QA runner. The prior adopted
data verification also passed actual bounded source/probe receipt reads,
100 CFR picture frames and 48000 stereo PCM16 DC samples, native serializer,
validator, in-memory JSON revalidation, preflight and re-import, and refusal
of a nonzero end clock beyond a day. No real media was used. That is not
a live probe in the native editor, media registration, disk save/load,
browser, render, Photoshop/Final Cut host, MCP, or OS-containment proof.

This newer product-base candidate only includes the pure source projection,
receipt contract, adopted native data contract and source-pinned read-only
witness; the prior generator and diagnostic launchers are intentionally
not carried forward. The actual retained source/probe identities do not
change. New integrated source pins and independent actual acceptance are
required before claiming the same native-data evidence on this version.
