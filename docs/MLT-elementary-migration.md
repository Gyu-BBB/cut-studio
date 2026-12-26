# Elementary MLT editable cut import (QA-05 partial)

There is now a separate Korean-default/English `Import elementary MLT picture
cuts` project exchange action. It accepts a narrow independent authored MLT
XML subset, **not arbitrary Kdenlive `.kdenlive` projects**. Previous fixed
OTIO→native Kdenlive QA fixture and stock effect-stack routes are unchanged.

Primary upstream grammar:

- [MLT XML](https://www.mltframework.org/docs/mltxml/) and the [Playlist API](https://www.mltframework.org/doxygen/classMlt_1_1Playlist.html): producers precede a playlist, entry `in` and `out` are inclusive producer frame indices, repeated producer references are permitted, and blank is timeline length. An `out` of 5 with `in` of 2 represents four frames, not three.
- [MLT profiles](https://www.mltframework.org/docs/profiles/?rev=4) and [time properties](https://www.mltframework.org/blog/time_properties/): explicitly declared normalization and rational frame rate; timecode and clock formats exist but are refused in this strict integer-frame subset rather than rounded.
- [Avformat producer](https://www.mltframework.org/plugins/ProducerAvformat/): file source and absolute stream indices, `audio_index=-1` disables audio. The narrow import uses only an explicit silent video source at video stream index 0. None of these docs establishes general Kdenlive project compatibility or matching render output.

Supported XML is an unadorned `mlt` root, exact explicit `profile` first (HD
1280×720 or 1920×1080, 24/25/30 fps integer, progressive, square pixels,
16:9 and declared 709), 1–4 unique `producer` elements with exactly resource,
mlt_service=avformat, positive integer length, audio_index=-1, video_index=0,
and one final playlist of 1–64 ordinary hard cuts, with optional leading or
intervening positive integer blanks. Resource is an inert simple basename
MP4/MOV only. No actual path/URL, root/profile/service override, user command,
network reference, tractor/filter/transition/nested/audio/multiple tracks,
unknown metadata/attributes or unused producer is accepted. Duplicate names,
refs, IDs, consecutive blanks, trailing blank, bad clocks and source overrun
refuse. No external entities, DTD, PI, CDATA, escaping, namespaces or alternate
encodings; explicit size/depth/object bounds. No MLT binary invocation.

`POST /api/exchange/mlt-elementary/inspect` accepts canonical base64 plus
exact original-byte SHA256 and profile identifier. It returns only anonymous
source ordinals and lengths, exact half-open cut/frame intervals, total and
gap count. Original names, resource text and producer IDs are not returned.
`POST /api/exchange/mlt-elementary/preview` additionally requires explicit
acknowledgment, complete unique sourceOrdinal→registered assetId selection and
a list of available registered asset IDs. Invalid graph/map is refused before
any media read. It probes only selected app-owned registered silent MP4/MOV
originals (new route-specific fixed MOV/MP4 demuxer, file-protocol-only
stream and packet probes, disabled data references/absolute reference paths,
existing bounded packet-clock acceptance and an independent per-route
single-scan semaphore; no changes to Premiere probes), verifies exact declared source extent, dimensions, integer CFR
packet grid, and builds a new native editable project through actual native
validation without writing a project. Cut order, asset assignments, source
in and duration, and record positions must survive validation exactly. No
original path is opened, compared or matched; identity remains the operator's
assertion. MLT blank timing is preserved, not the rendering of blank/background
pixels (MLT blank/consumer semantics differ by graph). No render parity claim.

UI requires explicit distinct media selections, consent to source-clock-only
verification and final separate-project consent. It opens a new unsaved dirty
native project using existing recovery behavior, rather than silently publishing
or overwriting a saved project. User can save normally. Unsupported rich MLT or
Kdenlive projects refuse instead of losing data. Existing media assets and
source file paths are not modified. Korean and English labels are provided.

Pure independent synthetic tests verify exact inclusive→half-open frame
conversion, two gaps and shared source, anonymous projection, real native
validator with injected registry/packet witnesses, revalidation, overrun,
clock mismatch, unsupported/rich XML and wrong mapping refusal before media
access, and static read-only route/explicit UI consent boundaries. These are
not actual media/FFprobe, native HTTP/browser, Kdenlive host, MCP, actual
render or complete QA-05 verification. The existing richer `.kdenlive` host
acceptance remains blocked and feature count is unchanged.

## Elementary native picture-cut export (source-only)

The separate `POST /api/exchange/mlt-elementary/export` and Korean/English
exchange action write the same strict MLT grammar documented above. The raw
native project is checked directly before register access (not normalized
through a potentially lossy transform): one ordinary unlocked, unmuted
visual track, 1–64 plain video clips, no extra tracks/assets, no effects,
transforms, retiming, audio, markers, range, nonzero sequence start or unknown
project/clip/track properties. Default geometry only. Fractional frames,
overlaps and excessive intervals refuse. One to four sources must cover all
registered assets used and every independent label must be an explicit,
unique, case-insensitive simple MP4/MOV basename with the same real extension.
No actual private filename/path, URL, asset ID, title or track name is
serialized. The UI names the chosen assets locally, asks for each label with
no default, explains that project/track names, IDs, media metadata and the
media bytes are not represented, and requires separate explicit consent.
The user must supply the matching named media separately; no copying,
renaming or resolving of external resources occurs.

The route shares the import's single scan gate and fixed MOV/MP4-only
stream/packet probes, exact dimensions, silent single video stream and
integer CFR frame extent. Exact source in/out and all leading/interior gaps
are serialized in the MLT frame clock; inclusive out = native exclusive out
minus one. Repeated cuts reuse one producer, and no trailing blank is invented.
Unknown or unsupported content refuses before registry access where possible;
source timing/extent mismatch refuses before returning XML. The returned XML
is independently parsed by the existing strict importer as a self-check,
then the browser downloads a fixed basename rather than a private title.
No project or media publication occurs, no MLT execution.

Pure tests inspect raw XML with a separate standard ElementTree oracle,
verify explicit profile, two producers, repeated source, two blank runs,
exact inclusive intervals, native roundtrip timing via independent fixture,
stale source/clock/overrun/unsupported flags/paths refusal, and verify static
endpoint/UI consent contracts. No actual browser, native HTTP, media probe,
Kdenlive host, gap rendering, MCP, or full QA-05 claim. This adds a usable
bounded export contract, not general Kdenlive file interoperability.

### Held native MLT export/reimport witness (not executed)

The separate source-only QA candidate reuses the earlier reviewed exact
Mac ARM64 bootstrap, fixed runtime pins, source-byte import isolation,
kernel loopback-only positive/negative controls, scoped process ownership,
idle and resource caps, wall/log bounds and cleanup. Its source closure
is freshly pinned for the exact export feature; no native execution or
probe has yet occurred. Caller must supply the reviewed exact HEAD and
bootstrap SHA. The private staging root and opt-in are distinct from the
earlier import-only witness. No browser, existing data, user media, live
app port, external download, MLT executable or Kdenlive host.

Two fixed independent synthetic 30fps 1280×720 silent H.264 videos are
authored as MP4 and MOV (12 and 18 frames), using the unchanged
single-thread small gray-grid generator, bounded independent source decode
and explicit MOV-only FFprobe clock oracles. Register both via the native
API. Save an independently authored native three-cut project with two
blank runs and repeat use of source A, plus an unrelated saved sentinel.
Export from that saved native project, explicitly consenting to two
different handoff basenames. The independent standard-library XML oracle
checks every profile attribute, source length, resource, and inclusive
cut and blank length against literal expected wire values, with no
original source names/IDs/paths. The native export must not modify the
private data inventory. Remap the exact output bytes to those same
registered originals, import preview, save only the separate new project
and reopen it, checking all native frame intervals. Existing authored
and prior projects, registered and source media, and full inventory
outside the single new project must remain byte-identical. Twelve
unsupported requests cover false consent, missing mapping, path/URL,
wrong source extension, locked track, visual transform, audio, markers,
export range, source overflow and mismatched clock; native rejection
must preserve the complete stage inventory.

Pure static tests verify independent fixture/XML/native roundtrip oracle,
mutation/refusal of claimed host or changed XML, proof schema/order and
exact source hashes without spawning any subprocess, calling HTTP, using
the native media tools or invoking a Kdenlive host. Actual native HTTP
acceptance remains held until fresh approved guard and review. Even a
successful result is elementary cut and gap timing, not picture/render
parity, rich project compatibility, browser, MCP or full QA-05.

### Accepted actual scoped native MLT export/reimport

Actual guarded Mac ARM64 native HTTP acceptance of exact source commit
dca0990d4b918696b0300f3b317d66db81458b12 completed with exit 0 in owned
QA session 82490. The complete closed stage sequence reached accepted.
Independent actual media evidence: 2 physical silent synthetic sources,
30 independently decoded source frames, 2 actual registrations, 3 exact
editable cuts across 15 timeline frames with 6 gap frames. The independent
XML oracle accepted exact inclusive bounds, declared profile/clock and
reused producer; only operator-declared basenames were serialized.
Export and reimport preview were read-only; the separate new project was
saved and reopened with exact cut timing. All 12 invalid requests refused
without changing the private inventory. Original media bytes, unrelated
prior project and authored source project were unchanged. Kernel loopback
boundary and owned cleanup passed.

This is actual elementary native HTTP and media-clock evidence, superseding
the held/not-executed status above for this exact witness only. The
application renderer and gap/picture parity, real Kdenlive host and rich
Kdenlive project support, browser UI, MCP and source identity remain
unverified. QA-05 is still partial; no general compatibility or completion
claim is made. No rerun or change to product code was made by this
evidence-only update.
