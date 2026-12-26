# KDL-PRJ-03 authored project metadata (source implementation)
 
The ordinary project editor now has a bilingual dialog for explicitly
authored author, description and copyright fields. Metadata is sparse,
optional, undoable through the ordinary project mutation path, and carried
by the existing save/reopen validator. Legacy projects retain absent shape.
No automatic identity, source tags, filename, account or system data is used.
Only an explicit checkbox opts into publication within standard composited
MP4/MOV outputs; the dialog warns shared files expose the values. Clear all
fields and uncheck to remove the metadata. Cancel, stale revision and no-op
do not commit. Bounds: 120/600/120 Unicode code points (and 480/2400/480
UTF-8 bytes), no Unicode control/unassigned/private-use/line-separator
characters except LF in description. No normalization/truncation of values.
 
For ordinary H.264/HEVC MP4 and ProRes 422/4444 MOV, global metadata is
explicitly mapped from no input and fixed authored key/value argv pairs
are added before the output path. No shell, filter, arbitrary option/path,
or user-defined tag names. Explicit mdta container tags preserve exact
author/description/copyright in both variants; existing additive faststart
flags remain. The optional loudness remux receives the same authored
metadata only when enabled. Before ordinary publication, FFprobe reads
only the three selected global tags via the existing cancellable staged
reader; mismatched/missing/unrequested tags refuse publication. Existing
private/MCP/video and special source-preserving/nested outputs are not
certified for this metadata lane and reject explicit opt-in; WAV, STEM,
PNG/TIFF do not include these video tags. Existing no-opt-in paths do not
change their encoder arguments or output verification.
 
Primary FFmpeg n7.1.1 evidence:
- [MOV/MP4 muxer mdta option and branch](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n7.1.1/libavformat/movenc.c)
- [MOV/MP4 demuxer metadata parsing](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n7.1.1/libavformat/mov.c)
- [Additive flag option parsing](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n7.1.1/fftools/cmdutils.c)
 
Prepared Python/Node deterministic tests, including exact Unicode and
literal option-like text, closed schema, no opt-in/legacy argv behavior,
loudness remux, strict readback/refusal and dialog stale/cancel/no-op. Local
pure runtime guard is held; these tests were not executed in this turn.
Source/syntax checks only. No actual browser, native FFmpeg/FFprobe, MCP,
Kdenlive, Adobe or other host acceptance.
 
## Held acceptance criteria (not run)
 
Separately reviewed guarded private local server: fixed synthetic two-frame
title/solid-color project and nonmusical PCM only if independently needed
for loudness, no user files. Save authored values (incl Korean, equals,
quotes, newline in description); reopen exact. Render tiny ordinary MP4
and MOV under approved resource bounds, independent FFprobe verify exact
three global tags, packet/frame and audio clocks, output pixels and prior
project/source hash. Render no-opt-in or clear metadata: compare legacy
behavior and absence of the authored values. Exercise readback refusal with
pure fixture, source-preserving and private export opt-in refusal before
publication. Test loudness separately with a fixed nonmusical signal if
guard permits; do not claim it tested from ordinary cases. Real browser UI
remains separate: explicit consent, undo/redo, cancel and stale guard.
