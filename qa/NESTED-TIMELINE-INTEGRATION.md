# First-class nested still clip: integration contract (not enabled)

The ordinary Cut Studio project remains the owner of its tracks, media
bin, and normal clips. In the next migration it can also own one
`nestedTimeline` v1 descriptor. The descriptor stores one visual track,
same-project child nodes and stable parent instances in integer frames.
It does not store generated leaves, duplicate child media, or reference
an external project/file path. The private virtual root is used only to
call the existing graph resolver. One supported track, eight child
nodes, 16 parent instances, 60 seconds and the existing expansion cap
keep the initial scope bounded. This first patch deliberately has no
product schema, endpoint or app changes.

- **Persistence and ownership:** Gate `server.validate` and `/api/save`,
  native file import, recovery autosaves/draft restore, migration,
  relink, and native `/api/project/:id` together. Keep v1 ordinary files
  byte-compatible and never ignore a present unsupported descriptor.
  Parse only after validating ordinary fields, resolving IDs in the
  owning project's asset bin, and checking actual local PNG/APNG status
  with `nested_preview.static_png`; reject audio, moving media and
  borrowed IDs. Support an atomic whole-project revision check in
  addition to the descriptor revision before replacing a child or saving
  parent changes: the current pure CAS does not lock filesystem state.
  A native descriptor is stored rather than its materialized view.
- **Primary timeline:** Render parent descriptors as single blocks with
  independent start/source/length, and resolve children when the playhead
  changes. `static/editor.js` must preserve the descriptor through
  save, dirty/autosave/reload, alternate workspace views and undo.
  Initially allow only explicit trim/move on the same supported track
  and delegated child edits. Disable or transactionally refuse normal
  split, ripple, transition, links, reparenting, retiming, track changes
  and destructive operations that would shift, replace or invalidate
  placements. Undo a child edit as one revision, not separate leaf edits.
- **Preview and output:** Parent seek can use `Timeline.frame` (gaps
  return none). For export, resolve an immutable transient copy via
  `project_for_render`, and then validate it through the native
  H.264 path before invoking FFmpeg. Preserve ordinary clips, assets,
  audio, tracks and the original project identity. Do not write the
  copy or feed it back into editable app state. A clip's content should
  change after a child revision but its event/instance identity should
  not. Existing span/cache boundaries use project ID plus revision,
  never project ID alone. Gate track adjustments/mattes, interactions
  crossing the shared track, export-range/fps changes and unsupported
  codecs/formats until verified. Reject the case where no projected or
  ordinary source actually extends to the intended end.
- **Refusals and MCP:** Until explicit descriptor-aware support exists,
  refuse project package ZIP, interchange (EDL, XML, PSD, OTIO), asset
  relinking that targets nested children, and any split/range/render MCP
  tool that has not been updated. Guard their read/write entry points
  in both app routes and the separate MCP stores, so no path quietly
  drops the descriptor or returns a deceptively complete timeline.
  Read-only MCP may later disclose placement IDs/revisions explicitly.
- **Acceptance:** A real Mac browser should save/reopen a native
  project with two trimmed references to the same child, move only
  one reference, update that child once, verify parent playback at both
  linked positions and exact gap boundaries, and export H.264 with
  outside clips and program audio intact. A stale or unsupported
  operation must leave prior project bytes untouched. This patch tests
  the underlying contract and ordinary mixed clip/audio preservation in
  the render input, not those product-level persistence routes.

Run `python3 -B -m unittest qa.test_nested_timeline qa.test_nested_sequences qa.test_nested_preview`.

## Staged native persistence and full render API

A deliberately opt-in native project uses a new ID beginning with
`nest-native-` and the validated descriptor. POST
`/api/nested-native/save` with the exact two properties `project` and
`expectedRevision`; null is creation-only. GET
`/api/nested-native/:id` reopens the authoritative saved JSON and
reports both project and graph revisions. POST
`/api/nested-native/render` with exact `id` and `expectedRevision`
projects a pinned copy and submits ordinary whole H.264/AAC MP4; poll
the ordinary render task endpoint. The application state is not mutated
and the temporary materialized view is never persisted. An atomic
in-process save guard rejects stale revisions, accidental ID reuse, and
legacy overwrite attempts even if a caller omits the descriptor.

Until a descriptor-aware preview is integrated, the main editor project
list omits these projects and ordinary open/relink/save, migration,
package/interchange/range rendering and MCP timeline operations refuse
a descriptor. No visible new main-editor feature is enabled. The former
separate workbench is unchanged. Scope is 720p30 (up to one minute), one
nested visual lane, registered static PNGs, ordinary stills/audio and
whole H.264 export, not a general timeline or cross-application format.
Storage preserves forward-compatible extra JSON fields as supplied;
this does not imply interpreting their semantics in output.

On Mac Chrome run
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_nested_native_store_browser.cjs`.
The test starts the actual local app with an isolated project/media store,
loads its shell, exercises the dedicated API, reopens saved JSON and
decodes two real H.264 exports. The sampled RGB tolerance is five levels
per channel; decoded PCM is byte-identical between revisions and contains
the original fixture tone. Stale/invalid revisions, unsupported clients
and a body stripped of its descriptor leave the prior file byte-identical.
The ordinary UI preview itself is not verified or exposed by this patch.

## Separate protected preview and workbench save-as

The experimental workbench can explicitly **save as a new protected
project** at 720p30. The workbench recipe remains independent: root
still items become ordinary still clips, root references become native
placements, and children remain editable data in the descriptor. A fresh
reserved ID and creation-only revision are passed on each action; no
existing project can be overwritten. The workbench shows a link to the
separate read-only preview page. This is not a native editor, and no
legacy save/open safeguards are removed. The separate workbench has its
own JSON editing; saving as protected does not create live sync to it.

The viewer requests the latest stored revision and submits the ordinary
whole H.264/AAC renderer. The playable media and download link point to
the same MP4. Before exposing the result it checks that the source
revision still matches. Focus/play also recheck and invalidate an older
shown revision; there is no continuously running monitor. Rendering
creates an ordinary MP4 in the export store without editing the original
project. It is rendered playback, not instant interactive timeline
editing. The source remains opt-in and excluded from the legacy app.

The Mac Chrome native store test uses the actual viewer, seeks inside
the first clip, both linked instances, an internal gap and the final
clip after editing the child and moving one placement. Old preview is
invalidated on focus and a distinct MP4 appears after refresh. FFmpeg
RGB matches source colors within five levels per channel. Mac Chrome's
decoder produced a separately measured maximum difference of 18 levels
per channel from the synthetic RGB source in this test; the browser
still sampled the correct frame/color, with black gaps exact. The
downloaded MP4's non-silent decoded PCM is byte-identical across both
revisions. The same test confirms the workbench issues an independent
protected ID and legacy open still refuses it.

## Protected parent/child editing (experimental)

In the separate protected page, **Preview latest revision** now loads
editable native data as well as rendering the current preview. The
parent table shows ordinary clips as read-only ranges and each linked
instance as one row. Set a linked row's start, source offset or frame
length independently. Edit the timing and still selection of an
existing child item once to update all linked windows. The still picker
only exposes inspected same-project PNG IDs. There is no new-track,
new-node, media upload or regular clip editing in this view.

Input changes live in the browser until **Save changes and preview**.
Saving uses the same whole-project expected revision as the protected
API, persists the nested descriptor (not flattened clips), and requests
a new ordinary H.264/AAC file. Switching revisions with pending edits
asks before discarding. Another writer's revision causes a visible error,
leaves the unsaved draft available, and keeps the newly saved project
unchanged. A failed render after successful save is reported separately.
The legacy app still cannot open, save or flatten a protected project.

The Mac Chrome native store test now changes parent placement and source
trim and edits the shared child through actual protected UI fields, saves,
reopens, verifies values, and seeks the new actual MP4. Ordinary ranges
have no input controls. Pixel expectations remain separate for Chrome
and FFmpeg, and non-silent decoded PCM matches the previous render
byte-for-byte. A simulated concurrent revision rejects the UI save and
preserves both the winning file bytes and the losing local draft.

## Protected discovery from ordinary Open

The ordinary **Open** dialog lists **Protected nested projects** in a
separate section, newest saved file first. These entries are not supplied
to the legacy project selector. The section shows up to 32 entries using
a bounded metadata-only scan of protected filenames and saved descriptors;
opening still revalidates the entire graph and managed PNG sources. Titles
and locale-aware save times are displayed as text, not interpreted markup.
A protected item opens the correct isolated editor in a new tab with no
opener, leaving the current ordinary project and its dirty status intact.
The editor loads its saved parent and child fields on navigation, but
does not start rendering until the user requests a preview.

The native browser regression now stops the test server, starts a fresh
process with the same isolated project store, and uses a new Chrome
browser context. It verifies protected recency ordering, project-list
separation, opening the correct parent and shared child in a new tab,
no automatic render, preservation of an ordinary dirty document and
byte-identical originals. The same run verifies the protected UI edit,
real H.264, audio and failed legacy-open/mutation safeguards. Creation
remains via the workbench save-as path; this feature adds no conversion
of the ordinary editor's current project into a protected project.
