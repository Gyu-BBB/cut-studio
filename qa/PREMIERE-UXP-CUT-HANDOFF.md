# Premiere UXP picture-cut handoff (source-only prototype)

Native adapter source: `native/premiere-cut-handoff`. No extension is installed or distributed. No Premiere host run has occurred. This bounded first direction produces a Cut Studio-defined JSON interchange file, not a Premiere .prproj/.prfpset, and Cut Studio has no Premiere return path. Import of this strict portable schema is available as a separate experimental operation, verified against mock-host output only.

The panel inspects only the active Premiere project/sequence using the official [Project](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/project), [Sequence](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/sequence), [SequenceSettings](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/sequencesettings), [FrameRate](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/framerate), [VideoTrack](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/videotrack), [VideoClipTrackItem](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/videocliptrackitem), and [ClipProjectItem](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/clipprojectitem) API. SequenceSettings.getVideoFrameRate requires Premiere 26.2. File export uses the [UXP file picker](https://developer.adobe.com/premiere/uxp/resources/recipes/filesystem-operations/) with request-only access; no media files are opened, no host changes or remote calls are made. Source basenames are included for subsequent operator relink; this is not an anonymization feature.

The `cut-studio-premiere-picture-cuts-v1` object includes integer `ticksPerSecond`, `ticksPerFrame`, dimensions, sequential source IDs and basenames, and ordered `cuts` with half-open record `start/end` and source-relative `sourceIn/sourceOut`, in ticks. Only 24/25/30/50/60 integer FPS, one populated unmuted picture track, and up to 300 cuts in 30 minutes are supported. Empty picture tracks are ignored. Other tracks, effects, transform, color, markers, media timing interpretation, and rendering are not transferred or represented; this describes raw picture cuts, not equivalent playback. Overlap, transition, nested/multicam, relink-only media without a supported basename, and inconsistent durations fail rather than silently approximating. Host testing must check source/sequence endpoints and exact rate interpretation, speed semantics, actual panel and cancellation behavior, and representative real cut manifests before promoting native-host compatibility.

Offline check: `node --test qa/test_premiere_uxp_handoff.cjs`. It exercises documented API shaped mocks only. With a licensed host, use Adobe UXP Developer Tool in an isolated approved test to validate two owned fixture sources with known source and record offsets and an empty gap, then compare the exported numbers against the Premiere frames then test the mapped native import with that host output.


## Cut Studio opt-in import

From the exchange/XML menu select **Premiere UXP 영상 컷 JSON 가져오기**. Register original video files in the current project first. Every source must be selected by the operator; filename similarity never selects or loads a file. Up to eight mapped H.264/ProRes MP4/MOV sources with matching project size and integer FPS are supported. Each needs a single compatible zero-origin picture stream, and every frame packet must occupy the exact expected presentation interval. The scanner caps each source at 10,800 frames and all preflight work at approximately 15 seconds. Audio streams may be present but are muted on the editable copy. Output is a new Cut Studio project and the original project is not overwritten.

The UI discloses omitted audio, captions, markers, effects, transforms, color and source paths as well as the missing actual-Premiere test. `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_premiere_cut_import_browser.cjs` uses mocked UXP output and two small synthesized sources with exact nonzero offsets and a video gap. Native MP4 decoded to black/red/black/blue at the expected times with silence despite an audio tone in both inputs. Save, reopen, and original project byte identity were also verified.

## Native picture-cut JSON export

Select **Premiere UXP 영상 컷 JSON 내보내기** and approve the listed omissions. This opt-in export writes the same schema without media paths, registered asset identifiers or project name in the JSON. Ordinary hard cuts from one visible track are supported. Multiple populated tracks, visual effects, non-default transforms, transitions, retiming, unsupported files and inexact source media are refused rather than silently flattened. A source basename may still contain personal information; it is not anonymized.

Verified in Mac Chrome with `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_premiere_cut_import_browser.cjs --native-export`: two native cuts with distinct record/source offsets and a gap, actual JSON download matching the mock exporter’s independently assembled tick data, explicit relink to registered media, no change to original project, re-opened native copy, and decoded render. Rotation was refused prior to download.

### Premiere reverse-write boundary

Adobe’s [Project.executeTransaction](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/project) documents an undoable compound action and the host lock, and [SequenceEditor.createOverwriteItemAction](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/sequenceeditor) documents inserting a ProjectItem at record time and track indices. The latter does not accept per-cut source In/Out times or specify a video-only track sentinel. Transactions alone do not establish that this call creates the intended half-open cuts, will not implicitly add audio, or that preparing source trims avoids affecting other references to the same ProjectItem. No host mutation was added. A licensed test host and disposable test sequence with pre-registered test media is required to validate source trims, audio track behavior, no mutation of mapped source ProjectItems, zero-overwrite guarantees, supported rate/dimensions and undo before exposing a write command. This JSON is neither a .prproj nor directly importable into Premiere.

## Premiere-side read-only preflight (source-only)

The same uninstalled panel has a separate JSON/preselected-media check on Premiere 26.5+, gated by the [Media.getStart/getDuration](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/media) methods. In Premiere, open a matching sequence and preselect exactly the already imported source items in the Project panel. The check requests one JSON file through the UXP picker, verifies the bounded schema and target sequence settings, and reads the user's explicit selection with [ProjectUtils.getSelection](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/projectutils) and [ProjectItemSelection.getItems](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/projectitemselection). The unique basenames must match, and each selected clip must present the required integer [FootageInterpretation frame rate](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/footageinterpretation), zero-origin media clock and sufficient available duration. Matching basenames are not proof of identical content; the operator must select the actual originals. The panel does not enumerate files, open media paths, import media, or change sequence/project state. This is a metadata check; VFR cadence, footage conform, effects and actual output equivalence are still unverified.

### Acceptance with a real licensed host

1. Use an approved, disposable Premiere project on 26.5+ with two known source videos and a blank sequence of the manifest's size/rate. Import the owned sources manually; keep their original media untouched.
2. Confirm the real Project panel selection returns the chosen clips and that validated source end frames/durations match Premiere's UI; include one nonzero source trim, nonzero record offset, and a gap.
3. Confirm selecting the wrong items or fewer items, choosing a wrong-rate/shorter Premiere clip, or canceling the picker produces no successful match. Verify no new sequence/track items, no undo entries and an unchanged project.
4. Any subsequent edit adapter needs a separate trial on a disposable blank sequence: verify duration and half-open edges against independent counts, verify no source ProjectItem duration/state or original media changes, with and without audio, verify no overwrite of an existing sequence, and verify undo and rendered comparison. The current check has no editing command.

Offline only: `node --test qa/test_premiere_uxp_preflight.cjs qa/test_premiere_uxp_handoff.cjs`. Mock success shows metadata mapping, not actual Adobe interoperability.

### Independent synthetic Save As / reopen evidence kit (host testing still blocked)

The original checklist is now executable as a local, offline **evidence
comparator**. It does not run Premiere, create/edit a .prproj, open project
content, generate a plugin, or claim compatibility. Prepare a new directory
and follow the generated instructions on an explicitly authorized disposable
host when one is available:

```sh
python -m qa.premiere_host_acceptance prepare /path/to/new-synthetic-fixture
# Follow README.txt to make only the two synthetic 1280x720 / 30 fps sources.
# Capture real original-before.json via the existing read-only UXP panel.
python -m qa.premiere_host_acceptance record-original /path/to/new-synthetic-fixture 26.5.0+123
# Actual Save As, edited copy reopen, and original reopen in Premiere manually.
python -m qa.premiere_host_acceptance verify /path/to/new-synthetic-fixture
```

Use the actual observed Premiere build instead of the sample build number.
The utility creates four independent expected manifests for a nonzero record
offset, nonzero source trim, repeated source and gap, plus a fixed three-frame
right trim of the middle cut. It compares actual captures by synthetic
basenames rather than by assigned source IDs, rejects extra/unknown schema
fields, invalid ticks and substituted trim values, witnesses the original
project and source bytes **before** authoring a copy, and checks distinct
files and unchanged hashes after reopening both projects. All evidence names
are fixed, files are bounded ordinary files, witnesses are never overwritten,
and evidence file names/contents are not included in error output.

The [official Project.saveAs API](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/project#saveas)
now explicitly describes the active project/object rebinding to the new copy.
The checklist therefore requires reopening the original explicitly before
any independent verification; reusing an existing Project handle is not proof
of original identity. The [VideoClipTrackItem API](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/videocliptrackitem)
defines sequence start/end versus source-relative In/Out; frame comparison
does not rely on ambiguous display timecodes. [SequenceSettings.getVideoFrameRate](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/sequencesettings#getvideoframerate)
requires 26.2; the kit requires 26.5+ to include the existing selected-media
preflight prerequisite.

A matching report is **only** matching operator-provided evidence, not
authenticated host provenance, actual Adobe runtime verification, native
project format support, effects, markers, audio/PCM, or rendered equivalence.
The verifier hashes opaque original/copy bytes but never parses their
contents. Actual replay, import/export of supported media, speed semantics,
render parity, Adobe effects preset and .prproj roundtrip need licensed host
availability and separate tests. Do not promote spec rows on this kit alone.

Pure synthetic checker tests use deliberately inert placeholder project
bytes, verify no overwrite, exact source and record timing, stale original
or source hashes, changed evidence, old/invalid version, and link rejection.
Existing adapter mock tests also pass:

```sh
python -B -m unittest qa.test_premiere_host_acceptance
node --test qa/test_premiere_uxp_handoff.cjs qa/test_premiere_uxp_preflight.cjs
```
