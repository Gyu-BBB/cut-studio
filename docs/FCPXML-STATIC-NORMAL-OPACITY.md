# Explicit FCPXML static normal picture opacity

New opt-in profile `fcpxml-static-normal-opacity-v1`; ordinary FCPXML
video, WAV, NDF, legacy exchange and other MCP paths are unchanged.
Previously static clip opacity was omitted by the ordinary exporter and
rejected by the importer. The new profile roundtrips the native editable
constant opacity, picture cut frame positions/source intervals, explicit gaps,
track name and supported NDF sequence origin, rather than flattening them.

Primary [Apple adjust-blend documentation](https://developer.apple.com/documentation/professional-video-applications/adjust-blend)
defines the opacity as a 0–1 fraction and normal blend mode as 0.
The [Apple adjustment elements reference](https://developer.apple.com/documentation/professional-video-applications/adjustment-elements)
separates static adjustments from animation. The exact supported encoding
is `<adjust-blend amount="0.375" mode="0"/>`. The documented descriptive
normal mode `0 (Normal)` is admitted on input and canonicalized to 0.
Only nonnegative decimal 0–1 values with at most three fractional places
are accepted; no exponent, rounding, fractional keyframe interpolation or
other blend mode. Omission is exactly native opacity 1. Native source
values must already lie on this decimal grid; values outside it refuse.

## Scope

Single normal silent video track, native supported integer frame rate and
same source/canvas dimensions. Explicit one-format FCPXML 1.14
library/event/project/sequence/spine, Cut Studio event label and strict
known asset/clip/gap grammar only; exact original-media local file URI
labels, no external file access from imported XML. No unknown fields,
roles, markers, comments, effect/animation nodes, audio, empty/overlapping/
implicit gap/tail segments, unsupported blend, transformations, additional
layers, unused native asset rows, AAF identity binding or silent
normalization. Source labels must map one-to-one to distinct selected
registered silent videos; duplicate aliases and conflicting declared source
duration refuse. Imported URI contributes basename only, never a file open;
the operator is responsible for selecting the actual corresponding source.
Original media identity and real host semantics are not certified.
The new routes use the already independently reviewed declared-picture
held-FD capture/probe instead of the old path-based FCPXML probe. On both
import and export, at most eight candidate registered sources are captured
under the canonical owner directory FD, exact nofollow/nonblocking single-link
owner-controlled registration JSON (2MiB each) and MOV/MP4 filename keyed
by ID; at most 64MiB per source / 128MiB aggregate. All exact source and
metadata bytes are hashed initially and after native validation, with
identity/time/size checks and directory recheck. The fixed existing held-FD MOV packet probe is unchanged. The new
profile-only stream query uses the same bounded held-FD command and
also requests container metadata (show-format), disables external data references and absolute paths,
file protocol only, bounded stdout/stderr and five-second command budget;
whole 15-second nonblocking single-request budget. Only single silent
progressive square-pixel H264/ProRes video at the exact integer-rate frame
clock with zero start, exact contiguous packet timing, geometry, source
extent and registry duration agreement is admitted. The same existing
writer.video_fields check is required in both directions and must agree
with the independently checked packet dimensions/count. Stream and
container start timestamps must be explicitly zero; conflicting embedded
timecode, HDR/BT.2020, rotation, rate or geometry refuse rather than
permit an import that cannot be exported. The exported local
URI is the exact captured registry basename/path, not a re-resolved XML URI.
No global registry reread for validation: use only the captured minimal
public picture metadata; optional existing registered metadata may be
compared for loss checks but derivative/proxy paths are not used. The
unverified original identity and host flags remain false. The exact held FD
probe behavior itself still requires actual Mac acceptance, not just mocks.
Subsequent media changes after the response are not certified.

The export route `/api/exchange/fcpxml/export-static-opacity` accepts only
profile + current native project, runs a strict neutral baseline comparison
and raw field checks before forming regular cut XML with exact normal opacity
adjustments. A zero-omission result is required; no unsupported visual/audio/
project state is quietly converted. The import route
`/api/exchange/fcpxml/import-static-opacity` accepts only profile + XML +
explicit available registered asset IDs. It verifies a closed structure,
strips only the independently verified static opacity node for the unchanged
base timing parser, then applies exact opacity and neutral silent volume
through the native validator, requiring exact cut/source/opacity state. It
preserves supported nonzero NDF origin and fresh native project identity
while refusing unknown and lossy content.

Separate Korean/English exchange menu actions. Export shows scope, counts
and local source-address disclosure before a local download (no media
bundled). Import uses available registered silent videos, previews the
strict result, checks for stale project and asks before opening as a new
unsaved native project. No /api/save or existing project overwrite by this
flow; manual save and normal recovery behavior remain available.

## Evidence

Four pure new test cases with independent literal FCPXML and nonzero 25fps
NDF91357, three cuts with exact relative positions, one explicit gap,
opacity 0, 0.375 and implied 1, repeated source. Native data validator,
independent exact adjustment element values and import→export→import
roundtrip required. Unsupported blend/missing explicit normal mode,
precision, values, animation, duplicate adjustment, audio, geometry,
remote URL, duration, unknown metadata, duplicate source declaration,
gap/offset, native extra/clamped fields and actual audio metadata refuse.
Eight additional pure held-FD registry tests cover exact captured snapshot and URI, malformed metadata/stream/packets, source-size refusal, metadata or source replacement during probe/validation, symlink and changed-byte refusal, with no global validator reread; symmetric stream/container metadata
contradictions (HDR/BT.2020, timecode, start, rotation, extent), missing
container and fixed probe arguments are checked with pure mocks. Thirty-seven Python tests total (including twenty-five prior pure FCPXML) pass unchanged. Two mounted event/HTTP
mock cases verify bilingual import/export, scope and unsaved addition,
cancel/stale/dirty and malformed/omitted result refusal. No actual browser,
HTTP, media probe, Final Cut host, rendering comparison, MCP or full XCH
acceptance verified. External host compatibility remains a separate test.
