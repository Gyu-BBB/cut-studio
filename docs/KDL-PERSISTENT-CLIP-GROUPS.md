# KDL-CUT-03 — held native persistent group slice

Source-only proposal on exact developer eb339e1. The explicit Clip groups
dialog can create a group from two or more distinct ordinary selected
clips and automatically include a reciprocal linked video/audio peer.
The group is a stable sorted ID with sorted members binding each clip ID,
track, kind, asset ID, relative whole-frame offset, duration, source In
and linked-peer ID. No nested/overlapping memberships, dangling IDs,
special caption/PSD/multicam/matte tracks, same-lane overlaps, transition/
crossfade dependency or partial A/V links. Locked tracks refuse create,
move and dissolve. Native normalization independently verifies authored member geometry before
and after ordinary normalization. The v2 lane refuses any raw special
track/routing, transition/crossfade, multicam or derived graphic declaration
throughout the project, even a null/malformed declaration legacy normalization
would drop. It also rejects changed or omitted authored fields after native
validation (new canonical defaults are allowed); registry media metadata is
refreshed by ID with exact authored ID order. If an ordinary unsaved editor
state has discarded legacy optional values, save/reopen that v1 first rather
than silently normalize them in the grouping lane.
Selecting one group member displays all members and a group inspector.
The existing explicit Move multiple clips planner expands one selected
member to the entire group, previews group additions, moves all by the
same integer frame delta on existing tracks and checks source/bounds/
collision/lock constraints. One native snapshot/undo transaction per
explicit edit. Ordinary individual group-member edits are refused;
ordinary mutations are rolled back if they change grouped member data,
metadata or validity, and direct pointer/ripple commits are checked.
Group create/dissolve, selected group move and safe ordinary edits are
the bounded lane, not drag-group, cross-lane group move, duplicate group,
member effects, arbitrary group ripple/split/delete or full Kdenlive UX.

## Native persisted format and recovery

Creation deliberately changes the project document to native version 2
with an explicit clipGroups array. Older v1 readers must not open it
as v1. Last dissolve keeps version 2 with an exact empty array, for
safe native format continuity and Undo after save. Explicit "Save ordinary
project copy" becomes available after every group is dissolved. It
validates empty v2, converts to v1, validates ordinary content again,
publishes only a new UUID via the existing exclusive native migration
copy writer, and does not modify or replace the original v2 project.
Open the copy from the ordinary project list. This is not an automatic
downgrade. The old v1 format with absent group metadata stays unchanged.

Native v2 save/open and recovery validation opt in explicitly. Save
returns a canonical stored snapshot revision; subsequent v2 overwrite
requires the exact previous revision under the existing project lock.
A missing/stale token, or incoming v1 overwrite of a stored v2 file,
refuses before writing. Each load/reopen/restore-as-copy creates an explicit
client project generation, including reopening the same ID. A delayed old
save response/failure cannot adopt its token, mutate dirty state, replace the
new graph or force a new v1 session into v2. Same-session concurrent edits
retain their graph while adopting only that session's actual committed token. First v2 save of a v1 document uses legacy
save concurrency rules. Undo across first group creation after v2 save
retains the empty v2 envelope. Recovery opens a separate new UUID, not
an overwrite of the original, and preserves group membership. The new
guard does not guarantee stale-write prevention by a downgraded old
executable already holding a v1 draft; use the supporting developer
version for v2 files. No schema migration is adopted in a stable release.

## Explicitly unsupported routes

Ordinary server validation defaults to refusing native v2 before
normalization. Only native save/open/recovery, the fixed ordinary flattened media
render/range formats (H.264, HEVC, ProRes 422/4444 alpha, WAV PCM24, PNG/TIFF
sequences), and the explicit empty-v2 ordinary-copy action opt in. Direct
Rec.709/HDR copy/trim/crop/cut, stem export and loudness measurement are
refused before dispatch; known render options are separated from authored
project fields and passed only to the existing ordinary renderer.
Package import/export refuses v2 or group metadata at dependency check
before staging/publishing source media. Project migration stays v1-only;
native relink refuses grouped format. Generic EDL/FCP7/FCPXML/OTIO/
Premiere cut exchange uses default validation; the independent MLT and
static-opacity FCPXML writers additionally require v1/closed fields.
AAF export uses default validation. Editable layered PSD from timeline
refuses v2 before constructing sparse layer payloads; existing asset-only
PSD tools do not carry timeline group semantics. No native v2 MCP read/
edit/copy/package capability: the ordinary MCP saved snapshot gate
rejects non-v1 and explicit group fields. Old v1 absent unchanged.
Grouped-format interchange, package, relink, generic migration, editable
PSD and MCP are therefore unsupported; dissolve and make ordinary copy
first. Flat render does not promise to preserve editable metadata.

Prepared deterministic Node and Python tests, delayed same-ID GET/save
response/failure order mocks, strict raw/loss and nonflat refusal checks;
syntax only at this stage, no pure suite execution yet, no real browser,
MCP, native save/reopen/undo/drag/renderer, format-host or migration
acceptance. Independent source review and actual bounded tests required
before any publication. KDL-CUT-03 remains partial and no spec status or
version/release is promoted.
