# Audio-only AAF: two explicitly relinked mono originals

The explicit 25 fps audio-only native AAF profile now permits one or two
distinct registered 48 kHz PCM16 mono WAV originals and one to four hard
cuts on the one sound track. Every selected original must actually be used.
Each cut keeps its own exact source length, sample range, source handles and
timeline start, including initial/interior gaps and composition NDF start
timecode. Canonical source keys follow first timeline use, not the asset-bin
order or Mob vector order. One-source reports keep the existing wire shape;
two-source reports return both source keys and lengths, and each cut carries
its source key. The native relink dialog already supports two explicit
source selectors; the user must confirm that the physical files selected
are the intended originals. Matching file content is not inferred from
duration. Timing CSV preserves source key and separate source handles.

The physical AAF graph remains the existing bounded offline
ImportDescriptor/Filler SourceMob → MasterMob → SourceClip sequence, with
one Sound timeline slot and one Timecode slot, no essence media, paths,
locators, reference-ID preservation or source inference. The two distinct
source chains give five mobs including the composition, instead of three
for one source. All selected source chains are required; unsupported slot
marks, routing, reference aliases, trailing filler beyond the final cut,
gain, fade, transition, malformed clocks, unused sources, and source
overruns are refused. This is deliberately not the paired-stereo or
ordinary picture/audio profile; those routes and MCP approval scope remain
unchanged. This does not claim Adobe/Avid host compatibility or full AMWA
Edit Protocol conformance.

The existing AAF object model is explicitly supported by the pinned pyaaf2
1.7.1 release source: [mobs.py at 08dcc3dfe823ea5781db1cb657d9c2606557fcdc](https://github.com/markreidvfx/pyaaf2/blob/08dcc3dfe823ea5781db1cb657d9c2606557fcdc/src/aaf2/mobs.py)
defines the Mob/slot-specific SourceClip method; the
[AMWA AS-01 edit protocol](https://static.amwa.tv/as-01-aaf-edit-protocol-spec.pdf)
describes composition/clip references. No new AAF effect or codec grammar
has been invented. This extends the already implemented two-source
ordinary source-chain shape to the explicitly audio-only composition.

Pure independent fake AAF object graphs with two original lengths,
different master/source slot IDs, reversed Mob inventory, four hard cuts
and nonzero 25 fps clock exercise native planning, structural inspection,
explicit relink, edit and re-export planning; a separate in-memory writer
adapter confirms actual product writer graph/cut/clock selections. JavaScript
timing CSV asserts exact source keys/handles and rejects ambiguous,
unsupported and malformed reports. These are source/graph tests, not
pyaaf2 serialization, actual registered media, browser, host or MCP proof.
