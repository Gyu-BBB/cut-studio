# KDL-MED11 MOV AAC-LC source candidate

No actual run or native claim yet. Candidate extends the verified PCM16 MOV path
to an intentionally narrow AAC-LC MOV path. Exactly one 48 kHz native-duration
mono/stereo audio stream and one video stream; MOV major brand, source metadata
and captured owner FD validation, pre-existing 10-second/64 MiB/15-second
deadline, same per-process limits and no external references. PCM behavior and
binding remain the same. No MP4, HE-AAC/SBR, nonzero origin, resampling, mixing,
multi-stream, arbitrary edit-list or source effects support.

Audio packet timeline must begin with exactly one negative PTS -1024,
duration 1024 packet with exactly one Skip Samples record (1024 initial skip,
zero discard padding/reasons); subsequent packets start at PTS zero, contiguous
1024-sample blocks except the last duration 1..1024, ending at declared stream
duration. Decoded samples must be exactly declared duration or the independently
packet-derived full-frame extent (at most previous MAX_SAMPLES). The only
possible removal is the last decoded frame's declared-duration padding; no
sample insertion or inferred leading trim. Other representations refuse.
AAC plan binds codec and maximum decode extent in addition to existing source
and registry SHA, request and one-use approval. Output WAV publication,
uncertain state and recovery unchanged.

## Fixed future proof (not executed)
Use exact guarded native MED11 fixture structure and separate held code pins;
only authored synthetic 320x180 24fps 48 frames flat-color video and 96,000
samples/channel deterministic diagnostic scalar PCM. Encode the known synthetic
PCM into 48kHz AAC-LC MOV via pinned FFmpeg; do not compare lossy AAC output
with encoder input. Before HTTP upload, independently probe actual stream,
packet timeline and decoded frame PTS/nb_samples (zero-origin after skip,
contiguous through declared extent), fail closed if representation differs.
Decode AAC reference from the authored MOV with pinned FFmpeg and
`atrim=start_sample=0:end_sample=96000` to a separate canonical 48k PCM16 WAV,
then parse WAV sample data independently; compare selected start 14,000,
count 22,000 samples/ch, and full 96,000 samples/ch boundary separately
where budget permits, against reference exact PCM bytes. No audio output
playback. Mono and stereo scoped helper tests only until each actual witness
is run and passed; first native fixture stereo only. Reference must differ
from encoder input and channels must be nontrivial/distinct. If ffprobe
shape, decoder length or timing is not observed as expected, record exact
stage and refuse, do not relax acceptance or retry in the same slot.

Follow existing real native upload/plan/approve, exact registration pair,
replay and changed metadata refusals, process-local read-only recovery,
bin-only save/reopen and prior/source digest invariants. Reuse exact resource,
Seatbelt, isolated no-user-media/loopback-only limits; no browser/UI/MCP or
full original Kdenlive parity claim. Three new source-only helper tests plus
prior five prepared, independent peer needed before any execution.
