# Track stereo balance: component and next wiring gates

This is an internal component, not a saved mixer feature. Integer balance
−100…100 attenuates one **already normalized stereo** channel; the other
stays at unity. Center is a native no-op. There is no constant-power
mono panning, crossfeed, or implicit source channel conversion. The
Python filter declaration is not independent media verification; the JS
node connector is not physical browser verification. Tests are prepared
pure math and routing mocks only.

## Concrete integration order

1. **Common native audio graph.** The ordinary renderer in server.py
   currently appends gain/delay and audio labels separately for the
   normalized FX/fade branch, curveAudio and reverseAudio. Introduce a
   single post-normalization/post-FX balance stage before any asplit,
   stem routing, amix/limiter, or loudness measurement. Initially admit
   independently verified 48 kHz stereo ordinary normal-speed audio,
   embedded A/V and detached audio; mute/solo still has priority. Reject
   balance for curve/reverse, unsupported source layouts or special
   graph states until each is proven. The bounded HEVC concat path in
   bounded_cut_mix.py must reject a nonneutral balance candidate before
   bypassing this graph. HDR/Rec.709 copy/trim/crop and other specialized
   native paths must refuse it before queue or output creation.
2. **Exact audition route.** audio-meter.js owns track gain buses and
   measurement taps. Connect the existing stereo-normalized bus to the
   internal splitter/gains/merger, then master and **post-balance** meter.
   Include normal media-element and curve audition routing only when
   individually verified. editor.js presently falls back to direct
   MediaElement.volume or AudioContext.destination, neither of which can
   express independent stereo balance. For a nonneutral active track,
   failure to establish the exact route must stop/refuse audition with
   clear feedback, not connect direct or play an unbalanced fallback.
   Source monitor audition remains original-source and must not be
   labeled a track mix. Prove gain, mute, solo, seek, track switching,
   undo/reopen and stereo channel mapping on a real browser first.
3. **Persistence + operation boundaries.** Do not introduce an optional
   field into existing version 1 where prior validators can discard
   unknown track properties. Design a separately versioned ordinary
   mixer schema so older readers explicitly reject unsupported versions;
   reconcile group version 2 or refuse grouped/special graphs at first.
   Validate the integer value strictly, require exact stereo admission,
   define neutral serialization, preserve untouched track state and
   authored IDs in save/reopen/undo/redo/package copies. Audit track
   detach (editor.js and mcp_av_detach.py copy gain/solo), cross-track
   move, duplication/recovery, region/group edits, timeline-used package,
   fractional/nested projects and existing legacy exports. Unsupported
   raw/saved states must be rejected before normalization can drop the
   field, not converted to a plausible neutral mix.
4. **Publish only after parity.** For the supported native scope, use
   independent left/right signed PCM patterns at −100, −50, 0, +50,
   +100 and nonzero track gain; verify actual whole/range WAV and H.264
   video+audio channel samples/timing, embedded and detached A/V,
   mute/solo, post-balance meter and actual native save/reopen. Add stems,
   loudness, FLAC, MOV/HEVC, retime and other formats only after dedicated
   outputs; otherwise refuse them. No native copy or exchange output
   that drops balance: AAF, EDL, FCPXML, OTIO, MLT, direct Premiere
   interchange and unsupported settings/preset formats need either
   exact encoded equivalents or explicit loss refusal. Native packages
   need the new schema or a refusal. MCP must advertise exact scope,
   refuse unsupported new schema in generic readers, and use shared
   validation/approved copy/revision before exposing an edit command.

No saved project field, browser script registration, server import,
UI control, exchange behavior, or MCP route is modified by this component.
No track balance/pan completion credit until the above actual end-to-end
gates pass. The project-level completion count is unchanged.
