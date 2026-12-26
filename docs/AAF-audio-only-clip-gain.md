# Explicit audio-only AAF constant clip gain (XCH-12 partial)

An additional explicit audio-only clip-gain mode allows the existing
25fps one-track audio-only export (one or two manually relinked 48kHz
PCM16 mono WAV originals, one to four hard cuts) to retain per-cut
constant native linear volume 0–200%, exactly representable at six
decimal places. At least one nonunity cut is required for this opt-in.
Unity cuts stay ordinary SourceClips; each nonunity cut uses the existing
standard Mono Audio Gain OperationGroup with one SourceClip input and
one Rational ConstantValue amplitude. Source chain and each exact start,
duration, source ordinal, full source extent/handles and composition NDF
clock stay unchanged. No embedded essence, locator, reference ID
preservation, track gain, keyframes, automation, crossfade, fades,
plug-in state, rendering references, authored optional metadata or
unknown effects are accepted. Existing ordinary audio-only and picture/
sound or paired-stereo modes retain their original behavior.

The exact operation and parameter UIDs and arithmetic are the already
implemented [AMWA AS-01 section 12.17 Mono Audio Gain](https://static.amwa.tv/as-01-aaf-edit-protocol-spec.pdf#page=45)
and pinned pyaaf2 1.7.1 implementation. The pinned official source
[component model](https://github.com/markreidvfx/pyaaf2/blob/08dcc3dfe823ea5781db1cb657d9c2606557fcdc/src/aaf2/model/classdefs.py),
[OperationGroup](https://github.com/markreidvfx/pyaaf2/blob/08dcc3dfe823ea5781db1cb657d9c2606557fcdc/src/aaf2/components.py),
[definitions](https://github.com/markreidvfx/pyaaf2/blob/08dcc3dfe823ea5781db1cb657d9c2606557fcdc/src/aaf2/dictionary.py)
and [ConstantValue](https://github.com/markreidvfx/pyaaf2/blob/08dcc3dfe823ea5781db1cb657d9c2606557fcdc/src/aaf2/misc.py)
confirm the exact property names and APIs reused by the existing writer.
The new audio-only reader additionally limits the operation group,
operation definition, parameter definition and ConstantValue to the
canonical supported fields/names. Other authored comments, generation,
attributes, KLV, alternate effect definitions, custom units, extra
parameter state and equally valued unsupported shapes refuse rather
than silently dropping them.

The explicit export request carries audioOnly=true and
audioOnlyGain=true; old requests do not enable it. The Korean/English
export dialog only shows the separate gain checkbox in audio-only mode.
The relink dialog has its own explicit opt-in, using
X-AAF-Audio-Only-Gain: 1 for both inspect and exact revision-bound plan.
The worker accepts the new flag only in the bounded offline mode, requires
a genuine audio-only graph with at least one canonical nonunity gain,
and otherwise retains the old refusal. The returned report's new marker
is verified, and the native relink must retain exact clip volume. Timing
CSV uses the actual downloaded file and the captured mode, showing each
source key, source handles and gain; the unity row is unmarked. This
changes no default MCP approval or host/runtime permissions.

Independent pure graph/plan/relink tests exercise two original lengths,
four cuts with 0, .5, 2 and unity amplitude, exact source handles and
every timing field, nonzero timecode, edited clip volume/source in,
strict rejection, and the product's existing wrap/writer calls via
an in-memory independent adapter checking exact standard UIDs/Rational
values. Pure CSV tests verify all four gain/handle rows, reject
unsupported metadata, and retain existing one/two-source audio-only
and ordinary CSV fixtures. The historical audio-only mode still refuses
gain without explicit opt-in. No real SDK serialization, native HTTP,
browser, actual registered media, Adobe/Avid host or typed execution
was run. Earlier accepted typed AAF audio-only evidence applies to
plain cuts, not this gain extension. XCH-12 remains partial pending
a separately authorized reliable typed/host witness.
