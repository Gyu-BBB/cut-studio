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

An opt-in independent **native data-only** acceptance source is
`qa/audio_copy_interchange_data_witness.py`. It creates a fresh owner-private
/private/tmp fixture tree with six authored silent 0.5-second stereo WAVs
(two PCM16 originals/replacements and four PCM24 synthetic receipt rows).
It exercises actual native read_asset and receipt lookup, actual in-process
Handler save/project GET/migration/relink dispatch, direct package export and
exchange guard. No HTTP listener, socket, media probe, AU/VST3 execution,
SDK, host or render. The ordinary ZIP has independently checked bytes;
all refused routes assert unchanged fixture inventory. Exact recipe rows are
synthetic author metadata, not certified worker output. A Python audit hook
denies process/socket/ctypes attempts and unrelated file opens; it is a QA
assertion, **not** an OS sandbox or approval to relax an existing guard.

Only after separate parent-authorized resource/ownership preflight on this
exact isolated checkout, the proposed command is:

    cd /tmp/cut-release188-integrated
    env -i PATH=/usr/bin:/bin LC_ALL=C LANG=C CUT_STUDIO_QA_AUDIO_COPY_INTERCHANGE_DATA_WITNESS=1 /opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13 -I -S -B qa/audio_copy_interchange_data_witness.py --approve-private-data-only-audio-interchange

This is a source candidate, not executed here. Pure construction tests
`PYTHONPATH=.:qa python3 -B -m unittest qa.test_audio_copy_interchange_data_witness`
do not invoke actual Handler or create any file. Actual witness status
is false until independently authorized execution and exact proof verification.

The hardened candidate also requires the parent to verify the exact clean
witness commit (including no untracked checkout source), exact cwd, trusted
interpreter, closed inherited descriptors except stdio, and existing resource
gate before launch. The fixed source allowlist contains 411 exact tracked
root Python/VERSION files with SHA256, itself pinned by a literal digest.
Each is checked before importing actual app code; unknown checkout opens,
existing unpinned pyc, and all unrelated data opens refuse. The Python audit
checks lexical/canonical absolute paths, denies external mutation and
traversal, hardlinks only owned regular source-to-new-owned-target, rejects
symlink/chmod/chown/chdir and disallows arbitrary integer fd opens. The only
permitted low-level os.open is a read-only O_NOFOLLOW/O_NONBLOCK receipt JSON
in the exact owned media directory; fdopen requires its tracked stable
descriptor and path identity. All denied attempts invalidate the proof.
Inventory covers the entire limited generated tree, including ordinary ZIP,
held WAV, empty export/recovery directories and absence of refused.zip;
unexpected/symlink/non-owner or multi-link output is refused.

These assertions constrain the known trusted Python path; CPython audit
events are not a kernel syscall sandbox and do not cover every primitive
(e.g. stat or raw descriptor I/O). The trusted clean source and externally
closed descriptors are prerequisites, not inferred enforcement. Do not run
without an independently approved compatible resource/ownership boundary or
substitute the previous allow-default HTTP policy. No actual execution was
performed for this source-only hardening.

The first separately authorized actual attempt at 6dfc584 exited before
creating scratch at startup environment validation. An inert stdlib-only
boundary diagnostic, not a witness/app retry, reported true for all pinned
platform, architecture, CPython, flags, executable/prefix, three sys.path
entries, cwd, absent-site and all four expected environment values. The
sole extra key was macOS-injected `__CF_USER_TEXT_ENCODING`. An independent
inert probe confirmed its three bounded hexadecimal fields and effective UID
match (no actual encoding value logged). This is now accepted only as that
one startup injection, with exact effective UID and hexadecimal syntax,
then removed before source/media witness setup and app import; after removal
the environment must match the original four keys exactly. Every other extra,
invalid hint or altered expected value refuses. No guard threshold or
capability changed. Pure environment tests pass; actual repeat remains held.

Integrated candidate rebind: exact tracked root Python/VERSION digest list from e436a13ad09508086500a869461a756fb9ba3583 and fixed integrated worktree name. No change to the proven data fixture, audit, environment, receipt checks or cleanup. Actual integrated execution remains separately gated.

Integrated candidate rebind to cd62bc4f6c9d5d044ef47dad30cb6ea5bf7c73f3 / cut-release188-integrated, exact tracked root source digest list only; behavior unchanged, actual integrated execution separately gated.
