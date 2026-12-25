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
