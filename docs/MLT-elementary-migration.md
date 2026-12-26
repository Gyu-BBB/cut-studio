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

## Native profile v2 (source-only)

A separate explicit native-profile exchange option extends the existing
elementary picture-only route to the nine native project sizes and five
integer frame rates (24/25/30/50/60). It includes landscape HD/QHD/4K,
portrait HD/4K and the two square sizes. The profile is still progressive
with square sample pixels and declared 709. The profile's display aspect
is the exact reduced width:height ratio (16:9, 9:16 or 1:1), not a stretch
or a rescale. This follows the same MLT profile and integer time property
definitions linked above; a nonreduced or wrong DAR, non-square SAR,
interlace, fractional clock or non-native dimensions are refused.

The API envelope explicitly opts into
cut-studio-mlt-elementary-native-profiles-v2 for inspect, preview and
export using the same request endpoints; the existing v1 profile still
accepts exactly its prior HD/24/25/30 grammar and emits the same profile
attributes. The two new Korean/English UI menu entries select v2 without
changing the old menu actions. The response profile must match the
requested one before opening or downloading. v2 requires selected source
probe evidence explicitly reporting 1:1 SAR and progressive scan; source
dimension, exact CFR packet extent, single silent stream and selected
basename rules remain strict. Source frame limit remains 10,800, up to
180 seconds of source at 60fps; the same source count, clip count, scan
gate, XML/request limits, no writes, and explicit consent apply. No effects,
marker/range, extra tracks, locks, audio, compositing, nonzero clock origin
or general Kdenlive project support is added.

Pure tests independently enumerate 45 size/rate combinations, build
literal XML profiles, mock exact registered stream and packet clocks,
validate editable native project, export and inspect literal profile
and inclusive cut/blank wire intervals, and roundtrip to identical
native frame timings. Wrong aspect, fractional clock, field/SAR
mismatch, dimensions and source-clock mismatch refuse; v1 retains its
prior behavior. No native FFprobe/FFmpeg, actual 4K/60 media, native HTTP,
browser, MLT/Kdenlive, render parity or MCP was executed. QA-05 remains
partial. A later distinct guarded actual test is required for physical
source compatibility and render behavior; no assumption of multi-track
tractor compositing is made.

### Held tiny physical native-profile v2 witness (not executed)

This distinct Mac ARM64 source-only witness reuses the approved elementary
native HTTP guard, fixed tool hashes, captured source-byte loader, kernel
loopback controls, idle/resource/wall/log guards and owned cleanup. Its
exact new source manifest and opt-in are independent from the earlier
legacy import/export witness. No product modification, downloaded media,
private user data, live editor access, browser or host execution is involved.

The two predetermined low-burden synthetic H.264 cases are 720×1280 at
50fps (MP4) and 720×720 at 60fps (MOV), only four frames each. Source
generator has a fixed 16×16 gray luma schedule, 1:1 SAR, progressive scan,
single-thread encoder, exact video timebase and no audio. The separate
FFprobe and reduced-frame decoder oracle verifies observed size, exact
integer frame clock, SAR/progressive evidence, frame count, every PTS and
duration, and luma schedule. Each registered source is then selected by ID
for an independently authored exact v2 XML project: two cuts from the same
source with one leading and one interior blank, four record frames total.
Actual native preview must preserve geometry and cut timing without writes.
Each export uses one explicit inert label, and its raw XML oracle checks
exact rational DAR, clock, source extent, inclusive in/out and blanks
without using the product parser. The exact export bytes are reimported
using the same registered source, then four separately identified native
projects (initial and roundtrip for each source) are saved and reopened.
Original and registered source bytes and the complete prior inventory
outside these files must remain unchanged. Ten rejection requests cover
legacy v1 selection, mismatched source clock, wrong aspect, and v1/wrong
clock export. Errors must leave the full inventory unchanged.

Pure tests exercise the independent XML/native/wire oracles, explicit
legacy refusals, fixed source author commands, bounded closed evidence
and source manifest; no native media or HTTP tools have run. The distinct
actual witness is held until fresh independent approval and resource/idle
guard. Even a passing run will establish only these two native source
profiles and exact elementary cut/gap interchange; 4K profiles were
pure-tested only, and no rendered pixels, Kdenlive host, rich project,
browser, MCP or overall QA-05 completion are claimed.

### Accepted actual tiny native-profile v2 proof

Exact source e0ca218c647473be67109ba740195fa5c3c70227 completed the
guarded native Mac ARM64 HTTP witness in owned session 95393 with exit 0,
all closed stages accepted. Two physical synthetic sources were actually
registered and eight source frames independently decoded. Both portrait
720×1280 at 50fps and square 720×720 at 60fps passed the independently
observed square-pixel, progressive and exact declared DAR checks.
Four editable cuts across eight total record frames with four gap
frames were verified. Independent authored native v2 imports, explicit
basename exports, exact independent XML and reimports all passed, with
four separate saved native projects reopened. Ten v1/aspect/clock scope
refusals preserved the complete private inventory. Original and
registered source media remained unchanged. Kernel loopback controls and
owned cleanup passed.

This actual physical media and native HTTP evidence supersedes the
held status above only for those two tiny profiles. It does not establish
actual 4K/60 operation, application render or visual/gap parity, browser
UI, external Kdenlive host, rich projects, MCP or source identity.
QA-05 remains partial. This receipt changes documentation only; no
product code change or actual rerun was performed.
