# Registered materialized audio copy interchange loss guards

Ordinary native Apple EQ / Apple HighPass / Apple Dynamics copies are baked
WAV assets with immutable original IDs and recipe metadata in the local
registry. App-owned fixed VST3 copies have similarly scoped receipts. This
does not represent general plugin state, native track inserts or realtime
host compatibility.

Previously the portable ZIP exporter reduced every asset row to its ID,
then imported each media file with a new registration. The fixed VST3 marker
was refused, but Apple-derived WAVs could silently lose original ID and
recipe. Standard project interchange and native missing-media relink also
only guarded VST3; the paired-stereo PCM24 AAF planner had a separate path.
The same-registry project migration compared only basic asset fields, allowing
changed recipe metadata to be silently overwritten by the current registry.

This correction rejects project ZIP and native editable interchange including
paired-stereo AAF when any registered Apple copy or fixed VST3 receipt is
present, checking the canonical current registry as well as incoming JSON.
Native relink refuses either the derived asset or recorded original endpoint,
including source binding discovered in available canonical rows. An unrelated
valid relink is not blocked. Same-registry migration remains available only
when copy receipt fields (including types and bound asset ID) are exactly
unchanged. These are loss-prevention refusals, not portable recipe support.
Native ordinary editing/saving, existing copy creation and ordinary rendered
WAV export routes are unchanged. Previously flattened ZIPs or manually
removed metadata cannot be inferred or recovered from waveform content.

Pure test: `PYTHONPATH=.:qa python3 -B -m unittest qa.test_audio_copy_provenance`.
Uses synthetic metadata, real native validate / interchange planner functions
with registered assets mocked, and no actual archive/media write, AU/VST3
execution, FFprobe/FFmpeg, AAF SDK or browser. Runtime/editable project exchange
acceptance and generic plugin support remain unverified.

Missing media is not necessarily missing registration. Before relink,
a mapped missing asset's exact canonical ID.json is read in a bounded,
owner-regular, no-follow metadata-only check, with ID/filename validation.
A surviving receipt refuses relink even if the saved project omitted it.
Malformed/inaccessible registrations refuse rather than being treated as
absent. No missing WAV is read. A currently registered derived copy is
not accepted as a new generic relink replacement, because its original
binding may be a missing ID (and not part of the destination project).
If both canonical metadata and saved receipt are absent, former provenance
cannot be identified; ordinary relink is retained without a recovery claim.
