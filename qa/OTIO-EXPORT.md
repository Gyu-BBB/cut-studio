# OpenTimelineIO 하드 컷 내보내기

교환 → **영상 컷 OTIO 내보내기**. 단일 활성 영상 트랙의 겹치지 않는 무음 컷만 저장합니다. 프로젝트와 크기·정수 24/25/30fps가 같은 로컬 H.264/ProRes MP4/MOV를 대상으로 합니다. 평균·기본 FPS, 스트림 치수, 프레임 수, 시간 시작, 오디오 없음은 FFprobe 메타데이터로 검사하나 VFR 여부를 독립 판정하지는 않습니다. 앱 관리 원본의 file URI를 포함하며, 프록시나 클라이언트가 보낸 경로는 사용하지 않습니다. 다른 컴퓨터에서는 원본을 옮기고 다시 연결해야 할 수 있습니다. 경로 포함 안내에 동의하기 전에는 다운로드하지 않습니다. 효과, 마커, 오디오, 제목, 활성 범위와 복수·겹친 트랙은 묵시적으로 버리지 않고 거절합니다.

[공식 직렬화 형식](https://opentimelineio.readthedocs.io/en/v0.18.0/tutorials/otio-serialized-schema.html)으로, Mac Chrome의 합성 다운로드를 공식 OpenTimelineIO 0.18.1 파서로 읽었습니다. 두 컷의 타임라인 [3,11), [17,29), 소스 [4,12), [6,18) 프레임 및 앞·중간 공백, 로컬 URI와 기존 프로젝트 무변경을 확인했습니다.

[Kdenlive 도움말](https://docs.kdenlive.org/en/user_interface/menu/file_menu.html)의 별도 OTIO 가져오기 UI를 통한 실제 열기는 검증하지 않았습니다. Kdenlive CLI의 --verify-file은 native 프로젝트 검증용입니다. 이 검증을 Kdenlive 프로젝트 왕복 또는 기능 동등성으로 보지 않습니다. 컷 스튜디오의 OTIO 가져오기도 이 변경에 포함하지 않았습니다.

재실행: CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_OTIO_PYTHON=/tmp/otio-qa/bin/python node qa/test_otio_export_browser.cjs

## Guarded import round-trip

Keep the original media registered in the active project's bin and use the same
dimensions and 24/25/30 fps as the OTIO. The exchange menu's **Import video cuts
OTIO** previews the cut, gap, and total frame counts. Cancel does not write a
project. Confirm saves a separate editable project; the active project's file is
not overwritten. Missing originals are not imported or relinked automatically.
The serialized target URL is compared byte-for-byte to a URI generated from an
existing Cut Studio registry entry, never interpreted as a path or fetched.
Unsupported fields, multiple tracks, audio, transitions, effects, markers,
fractional/padded frames, and trailing gaps fail the whole import. Limit: 1 MB,
180 cuts, 24 video sources, 30 minutes. No guarantee of OTIO from other editors:
the file must match this strict subset. Kdenlive application interchange is not
claimed. Browser QA exports the file, parses it with official OpenTimelineIO,
cancels once, then imports the same file and checks persisted source and sequence
frame positions after reopening.

The inbound QA also authors a **second** timeline directly with the official
OpenTimelineIO 0.18.1 objects and writer. It deliberately reverses the two
sources, puts the first cut at frame 0, uses a different gap and source trims,
and omits optional available-range metadata for one clip. Cut Studio resolves
those pre-registered originals and reports the separately expected positions
and trims. This is independent format evidence, not Kdenlive application QA.

### Why Kdenlive application import remains unverified

The existing Kdenlive 26.12.0 macOS bundle contains the OpenTimelineIO 0.18.1
library. The app's documented route is **File → OpenTimelineIO → Import**.
In a disposable profile, offscreen and under a macOS sandbox that denied all
network and writes outside the temporary directory, the actual Kdenlive
`--verify-file fixture.otio` command returned 1 with a native project parser
error at line 1, column 1. This verifies that that CLI action is **not** the
OpenTimelineIO importer, not that the GUI importer rejects the file. The
Kdenlive source routes OpenTimelineIO import via a separate dialog, and the
distribution does not furnish its source-tree test executable. No GUI import
was attempted without a confirmed isolated interactive driver.

### Represented track editing-state guard

A locked track, sync-ripple track or PSD folder-raster track cannot be
represented by the bounded OTIO format. Export and the shared exchange
preflight now reject those settings before source access instead of silently
turning them into a neutral editable track on re-import. Neutral hard cuts
are unchanged. Pure tests compare the actual serializer and require no
media lookup on these refusals. This is not an external editor acceptance test.

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_otio_track_loss

### Sequence start clock (native single-lane subset)

For the same supported plain silent video track, a nonzero OTIO
`global_start_time` at integer 24, 25 or 30 fps is retained in the existing
native `aafTimecode` sequence-origin field (the same field used by FCP7 XML).
The cut positions, gaps and source trims remain relative; the origin is not
added to the record or media ranges. A start or sequence end beyond the same
24-hour interval, fractional/mismatched frame rates, invalid marker fields
or loss of the marker during native validation is refused. Nonzero-origin
projects that also retain AAF material/source bindings are refused before
media lookup (including unavailable bindings that native normalization might
otherwise discard). Zero, omitted and null start values retain the existing
zero-based behavior. The confirmation
shows the retained non-drop sequence clock where present.

Data-only tests use an independently authored OTIO-shaped synthetic input,
the actual native project validator, re-validation, re-export and re-import,
plus the actual native export route and preflight with mocked registered
source metadata. No actual OTIO SDK, media probing, GUI save/reopen, renderer,
MCP, Kdenlive, or Adobe host acceptance is claimed by these tests.

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_otio_sequence_origin

The independent retained-source clock contract additionally defines a distinct
three-cut, three-gap, 16-frame edit using the existing 30 fps / 12-frame silent
red/blue synthetic pair and an independently authored 01:02:03:07 global clock.
It validates native project timing without the product clock reader, real
native validation/re-validation, canonical OTIO time ranges and registered
source URL declarations, re-export/re-import, and four invalid clock refusals
before media access. The previously approved optional retained-source
Kdenlive marker-schedule test can invoke it only with the exact existing
four pins and source root after its unchanged source metadata/bytes check;
its unchanged final pin check remains. The pure contract itself never opens
files, probes, starts an app or calls an SDK. That optional data-path witness
is not actual HTTP registration or decoding. The fixed zero-origin Kdenlive
bridge refuses a nonzero native clock rather than claiming unsupported
sequence-origin preservation.

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_otio_origin_retained_contract

No current exact default-deny native HTTP lane composes the required real
FFprobe source gate with an isolated native server. Existing FCP7 metadata-only
HTTP sentinels are intentionally nonplayable and cannot prove that path;
the network-only client/server profile is not an authorization to add native
media execution. The actual HTTP, browser, decoder, SDK, MCP and host checks
remain pending; no guard or execution policy is changed by this contract.

## Adopted independent measured-source data lane

The new read-free `qa/otio_origin_adopted_data_contract.py` adopts the same
fixed successful explicit-VUI FCPXML synthetic source receipt and exact raw
probe/source/PCM predicates, without rerunning FFprobe. It independently
authors a 25fps silent picture timeline at NDF frame 91357, with three
relative cuts (record 2,10,23; trim 12,53,93; length 5,9,7), three gaps
and 30 relative frames. The final cut ends at measured source frame 100.
The native validator, native serializer and matching preflight are exercised
using isolated read/probe adapters; exact source URL, native marker,
record/trim ranges, available source range, in-memory JSON revalidation and
export/reimport are compared with an independent wire oracle. The legacy
zero, missing and null origin profiles retain their zero-start output.
Four malformed input clocks, an invalid sequence end and three AAF-binding
handoff operations must refuse before media lookup/probe as applicable.
Source data and project data remain unchanged.

The separate `guarded_otio_origin_adopted_data.py` candidate has the exact
same five successful evidence file pins, descriptor rules, fixed owned
inventory, root, CPython startup/prefix and read-only trusted-source audit
boundary as the prior FCPXML data guard. It pins its own exact 416-source
manifest (411 root Python/VERSION plus five proof files). Separately reviewed
execution may use the exact fixed root `/private/tmp/cut-otio-ndf-adopted-187`,
existing resource and input-idle checks, exact trusted CPython `-I -S -B`,
`CUT_STUDIO_QA_OTIO_ORIGIN_ADOPTED_DATA=1`, and
`--approve-fixed-adopted-otio-data`, within the same narrow process wrapper.
Tests use only independent synthetic sentinel bytes and mocked pins; they do
not read the retained evidence. This prospective data-only lane does not
verify a live probe, actual registration, disk save/reopen, HTTP listener,
renderer, SDK, OS sandbox, MCP or external editor host. It adds no launch to
the normal regression suite. Prior FCPXML/AUD/MOGRT exact integrated pins
must be rebound after any future release integration.
