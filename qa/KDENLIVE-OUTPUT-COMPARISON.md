# 같은 원본의 컷 스튜디오·Kdenlive 720p 편집 렌더 대조

맥 미니 M1에서 컷 스튜디오 0.29.0 (`b3db548`)과 기존 공식 Kdenlive 26.12.0 Apple Silicon 번들을 비교했습니다. 소스 MP4 두 개를 실행마다 새로 합성하고 두 프로그램에 **같은 파일**을 줍니다. 작업은 회색 클립 중간 분할, 오른쪽 구간 밝기 +25%, 파란 클립 이어 배치, 음성 유지입니다. 프로젝트를 합성 XML/앱 API로 준비하여 편집 결과를 비교했습니다. 사용자가 있는 Kdenlive 창이나 실제 프로젝트는 열지 않았습니다.

| 확인 지점 | 컷 스튜디오 | Kdenlive |
| --- | --- | --- |
| 타임라인 구간 | 0–14, 15–29, 30–59프레임 | 0–14, 15–29, 30–59프레임 |
| MP4 | H.264/AAC, 1280×720, 30fps, 디코딩 60프레임 | 동일 |
| 세 구간 중앙 RGB | (94,94,94) / (117,117,117) / (0,0,253) | (94,94,94) / (122,122,122) / (0,13,255) |
| 두 원본 음성 | 421Hz·733Hz 각 구간에서 검출; 다른 원본 신호 상한 미만 | 동일 |
| 처리 과정 관찰 1회 | 이미 실행된 로컬 API 요청→완료 약 455ms | 공식 앱 오프스크린 프로세스 시작→렌더 종료 약 4,917ms |

프레임 60장의 중앙 픽셀을 각각 확인했습니다. Kdenlive의 클립 인텐시티 125%와 컷 스튜디오의 밝기 +25%는 같은 편집 의도를 검증하는 설정이며 수학적 보정이나 색 변환이 일치하는 것은 아닙니다. 따라서 동일 픽셀 출력을 주장하지 않습니다. 두 시간은 시작 조건이 달라 **속도 우열 비교가 아닙니다**. Kdenlive UI를 클릭하지 않았으며 별도의 Cut Studio Chrome 작업 흐름 측정과 대조해 앱 간 조작 편의·지연·스크럽을 입증할 수 없습니다. 긴 영상·4K, 다양한 색공간, 실사용 프로젝트도 검증 범위 밖입니다.

## 다시 실행

macOS에서 기존 공식 Kdenlive 번들과 **내용이 비어 있는 합성 테스트용** Kdenlive 템플릿만 사용합니다. 기본 경로는 지정하지 않으므로 임의 프로젝트나 사용자 Kdenlive 설정을 찾지 않습니다.

```sh
python3 -B qa/benchmark_kdenlive_output.py \
  --kdenlive /path/to/kdenlive.app/Contents/MacOS/kdenlive \
  --template /path/to/empty-synthetic-horizontal.kdenlive
```

이미 설치된 FFmpeg/ffprobe가 필요합니다. Kdenlive를 오프스크린에서 `--verify-file`과 `--render`로 실행하며 HOME, XDG 및 설정 파일은 임시 폴더로 지정합니다. macOS 샌드박스가 지정 임시 경로 외 쓰기와 모든 네트워크 접근을 거부합니다. 컷 스튜디오도 임시 데이터 폴더와 별도 로컬 포트를 사용합니다. 합성 소스와 렌더는 작업이 끝나면 제거됩니다.

### 정적 회색조 효과 프리셋 왕복

설치된 Kdenlive의 stock `greyscale.xml`은 `greyscale` 효과에 조절
항목을 제공하지 않습니다. [MLT 프레임워크](https://www.mltframework.org/docs/framework/)에서도
이 고정 서비스를 사용합니다. 컷 스튜디오는 Save Effect Stack XML에서
추가 속성이 없는 `greyscale` 행만 기존 회색조 효과로 변환하며, 같은 행으로
내보냅니다. 알 수 없는 매개변수·꺼진 효과를 임의로 생략하지 않습니다.
다른 서비스 `grayscale`이나 밝기 제어 `brightness`·`avfilter.eq`의
대체 매핑은 아닙니다.

격리된 Mac Chrome에서 stock 행 가져오기·취소·승인, 저장·재열기,
브라우저 실제 다운로드·재가져오기를 확인했습니다. 생성한 SDR Rec.709
색·중성 12패치의 중심에서 실제 MP4와 설치된 stock MLT의 무손실 출력을
비교했습니다. 모두 R=G=B이고 관측 최대 차이는 1/255였습니다(허용 2/255).
색 보정을 적용하지 않은 stock 대조군은 8개 유채색 패치에서 채도 차이가
남았습니다. 이 검증은 정적 SDR 영상 1프레임이며, 다른 색공간·투명도,
효과 조합 전체 및 Kdenlive GUI 프로젝트 읽기/쓰기는 증명하지 않습니다.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_KDENLIVE_BUNDLE=/absolute/kdenlive.app \
  node qa/test_kdenlive_greyscale_browser.cjs
python3 -B -m unittest qa.test_kdenlive_effect_stack
```

### QA-02 고정 Kdenlive 프리셋 통합 검증

```sh
CUT_STUDIO_KDENLIVE_BUNDLE=/absolute/kdenlive.app \
  PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin \
  nice -n 12 node qa/check_kdenlive_stock_acceptance.cjs
```

설치된 별도 Kdenlive의 stock MLT에 알려진 서비스만 재생합니다.
사용자가 제공한 XML을 서드파티 앱에 실행하지 않습니다. 승인·취소,
저장·재열기, 실제 XML 다운로드·재가져오기와 영상/PCM 읽기를 짧은
합성 자료와 격리된 Chrome/앱 저장소에서 순차로 수행합니다. 7개
파서/직렬화 시험과 5개 브라우저 시험이 모두 성공해야
`CUT_STOCK_ACCEPTANCE` 영수증을 출력합니다. 영수증에는 허용 최대 편차와
실제 최대 편차가 각각 기록되며, 누락 항목·시간 초과·허용 편차 초과는
실패입니다.

| 범위와 독립 비교 | 맥에서 실제 최대 편차 | 허용 최대 |
|---|---:|---:|
| 좌우·상하 반전 각각 및 결합, stock과 8비트 휘도 | 0 / 0 / 0 | 각 3 |
| 결합 반전의 자체 투명도, ProRes 알파와 원본 위치값 | 1 | 1 |
| RGB 라우팅과 반전 순서, 각 엔진의 **자기 기준** RGB | Cut Studio 3 / MLT 2 | 각 4 |
| 같은 스택의 두 엔진 **절대** RGB | 14 | 16 |
| 흑백 임계값 128/132의 중성 휘도, stock과 RGB | 0 / 0 | 각 4 |
| 알파 임계값 128 정상/반전의 RGB 분류, stock과 비교 | 0 / 0 | 각 8 |
| 알파 임계값에서 자체 ProRes 알파 보존, 미적용본과 비교 | 0 | 0 |
| 회색조, stock과 SDR RGB | 1 | 2 |
| 고정 볼륨 0 / −6 / +3 dB, stock과 스테레오 PCM24 정수 샘플 | 0 / 1 / 2 | 각 3 |

RGB·휘도·알파 값은 0–255 코드 편차입니다. PCM은 채널당 19,200개를
전수 비교한 마스터 제한 **전** 스템 결과이며, 마스터 출력에 통상
적용되는 제한기까지 포함한 비교가 아닙니다. 임계값의 stock 상호
비교는 표시 색의 판정 기준이며, 알파 자체의 일치는 Cut Studio의
원본 합성과 무효화 대조군 사이에서만 확인했습니다. 고정 볼륨
두 엔진을 각각 원본×게인과 비교한 관측 편차도 영수증에 있습니다.

지원하지 않는 항목(모르는 효과를 끼운 스택, 애니메이션 임계값, 회색조
조절값, 애니메이션·정규화 볼륨)는 일부만 적용하지 않고 거부합니다.
확인 창을 취소해도 기존 프로젝트가 유지되며, 지원하는 효과라도
꺼진 항목이 들어 있으면 XML을 만들지 않습니다. 지원되는 고정 프리셋의
정해진 합성 자료 비교 범위이며, 모든 색공간·모든 키프레임·Adobe·
Kdenlive GUI 프로젝트 왕복·외부 플러그인 동작을 인증하지 않습니다.

### QA-02: one approved stock XML stack through local MCP

`--approve-kdenlive-stock-stack-copy TOKEN SHA256 PROJECT CLIP TRACK REVISION`
allows one `preview_kdenlive_stock_stack` / `apply_approved_kdenlive_stock_stack_copy`
pair. The operator supplies one mode-0600 `TOKEN.xml` of at most 4 KiB in
the private MCP media import staging directory. The XML is handled by the same
native data-only Kdenlive stack parser as the file picker. This narrower mode
accepts exactly an enabled horizontal flip, one static RGB permutation and
enabled vertical flip in that order on one otherwise plain registered still.
The tool never opens the image, runs an external engine/plugin, returns the
XML, or changes the original. It writes only a new private editable native
project with the selected clip's effect list populated.

Mac QA:
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_kdenlive_stock_stack_browser.cjs`.
An official SDK client runs from a metadata-only data root and a separately
approved data XML. The real native file picker reapplication and the approved
copy produce byte-identical decoded full-frame RGBA, including four
independently calculated flipped/channel-swapped quadrant samples. Incorrect
approvals, hashes and unsupported XML are refused. This is not a new
Kdenlive engine, Adobe effect conversion, or arbitrary effect ABI check.

### Source-only bounded native migration candidate (not host-accepted)

The existing documented OTIO import GUI remains unavailable to the approved
isolated CLI workflow: `--verify-file` is a native-project action, not an OTIO
import adapter. The earlier benchmark authored two distinct projects, which
does not establish file migration.

The QA-only `qa/kdenlive_native_migration.py` instead bridges the *actual
Cut Studio native OTIO export and guarded import staging* into a fixed
Kdenlive native project candidate using the previously app-generated empty
horizontal template. It refuses any template bytes other than the pinned
SHA-256, never interprets an arbitrary incoming XML or URL as media access,
and never writes or launches a host. The only permitted source names
are `red.mp4` and `blue.mp4` under one private synthetic root. The fixture is
1280×720, 30 fps, two twelve-frame silent sources, three plain cuts:

| Source | Half-open timeline frames | Half-open source frames |
| --- | --- | --- |
| red | 3–7 | 2–6 |
| blue | 10–13 | 1–4 |
| red | 13–15 | 7–9 |

The independent structural readback checks canonical MLT inclusive OUT,
source path identities, full duration and both gaps [0,3), [7,10), and refuses
wrong trim, gap, lane or profile. The pure regression exercises the real
Cut Studio validator and OTIO serializer/importer using exactly declared
metadata witnesses, not actual decoded media. The optional fourth test
requires the previously app-generated blank template (read only):

    CUT_STUDIO_QA_KDENLIVE_EMPTY_TEMPLATE="<exact existing synthetic horizontal template>" \
      PYTHONPATH=.:qa python3 -B -m unittest qa.test_kdenlive_native_migration

A real follow-up requires an approved private scratch root and two independently
verified silent CFR source files of twelve frames each. Source frames should
have distinct visual markers so output decoding can distinguish source trims
rather than proving only the cut color family. The native XML candidate can
then be built from the real OTIO export/imported plan by
`export_and_preview()` and `build_native()`, checking exact source and XML
bytes before/after. Kdenlive's actual native verify/render must use a separately
reviewed fixed isolated invocation with network denied, exact bundle/system
read access, owned scratch writes, and existing aggregate resource limits.
The old broader benchmark sandbox is not sufficient for that test. No
Kdenlive executable, system media process or GUI was launched in this
slice. This bridge is not a product native Kdenlive importer/exporter and
is not evidence of Kdenlive's own OTIO import, application acceptance, rendered
frame parity, GUI save/reopen, or foreign/user-project migration.

### Separate stricter verify-file-only candidate

The opt-in `qa/guarded_kdenlive_native_verify.py` consumes an existing owner
private mode-0700 root named `/private/tmp/cut-kden-migration-...` containing
exactly `red.mp4`, `blue.mp4`, and `sources.json` (mode 0600 regular files,
SHA-256 separately approved). These are independently generated synthetic
silent CFR sources, not ordinary user files. The source witness format
is `{"red":{"sha256":"<pin>","probe":{"streams":[...]}},"blue":{...}}`.
Use exactly the sanitized single-video-stream H.264 1280×720 30/1, 12-frame
probe fields consumed by the native OTIO gate (no audio, no extra side data).
Each witness SHA binds its own source; supplying the witness does not count
as independent decoding by this runner.

The runner first compiles native OTIO export/readback using the actual
validator and the exact pinned empty template. It checks the installed
26.12.0 binary, Info.plist and CodeResources pins, verifies the bundle using
a separate fixed codesign child, and may then launch only the existing pinned
Kdenlive binary once with `--verify-file`, offscreen/private HOME and XDG.
The policies deny default/network access; read scope is the bundle, system
libraries, exact input project/media files and own private profile, with only
profile writes. No render, no GUI, no general path execution, no fallback to
the legacy broad policy. Owned process group cleanup and unchanged recursive
resource thresholds are mandatory. On either outcome the operator's private
fixture, logs and candidate project are retained for review and must not be
published. A denied strict Qt/code-signature launch remains blocked.

    CUT_STUDIO_QA_KDENLIVE_NATIVE_VERIFY=1 PYTHONPATH=.:qa python3 -B -m \
      qa.guarded_kdenlive_native_verify "<owned fixture root>" "<existing bundle>" \
      "<exact empty template>" "<red SHA256>" "<blue SHA256>" "<witness SHA256>" \
      --approve-fixed-native-verify

This command has **not** been executed. The two pure tests check exact
commands and the default-deny policy; they do not prove that Qt will start
under that policy. Even a future exit-zero verifies only the native
verify-file acceptance and static compiler readback, not host rendering,
OTIO adapter, GUI save/reopen, or actual migration of user projects.

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_guarded_kdenlive_native_verify

#### Actual attempt stopped during source preparation

One isolated Apple Silicon preparation attempt used the exact previously
certified copied FFmpeg/FFprobe plan/receipt and verified runtime bytes.
The starting resource sample passed (outside CPU 34%, free memory 79%,
no outside media workers, idle requirement met). The first fixed
synthetic silent red H.264 encode failed with sanitized
`PERMISSION_REPORTED`. There was no guard denial; owned process cleanup
was verified. A 4,255-byte owner-private partial MP4 remained; it was not
decoded, independently accepted or used as a source. No blue source,
probe witness, or native Kdenlive project was generated, and the
Kdenlive binary was not launched. The candidate's verify-only command
was therefore not attempted. No retry or broader policy fallback was
performed.

The source writer policy allowed only the exact own output file for
writes, not data reads from that output. The requested MP4 faststart
operation may reopen its output for reading, which is a concrete
policy/command mismatch to investigate in a separately reviewed source
candidate. The sanitized failure is insufficient to prove that was
the actual cause. Existing resource limits and host isolation policy
remain unchanged.

#### Source-only normal-seekable MP4 preparation candidate

The new explicit `qa/guarded_kdenlive_fixture_prepare.py` uses the same
private relocated runtime plan/receipt SHA pins, whole runtime byte checks,
resource thresholds, exact own output path and strict default-deny
network/file policy. It requests ordinary seekable MP4, explicitly
`-f mp4`, without `+faststart`, no read allowance for the writer's output,
and no overwrite. This removes the possible relocation/reopen mismatch
without changing read permissions. It does not establish that mismatch
was the historical cause, and the previous partial fixture is not reused.

Each source is a fixed synthetic colored twelve-frame 720p30 H.264
fixture, no audio, with a distinct white marker position per frame.
Every subsequent probe/decode is a separate owned, read-only child
bound to that exact output SHA before and after. The stream oracle
requires one video stream, no audio, exact 12-frame decoded count,
the 1/30000 timebase and integer 1000-tick step, zero start and 12000
duration ticks. The separate two-row pixel strip decode verifies every
frame marker centre, every other marker exclusion and background color.
Only after both source proofs, final runtime byte pins and final resource
guard pass does the candidate publish the mode-0600 `sources.json`
witness by private atomic rename. A failure leaves no accepted witness,
and the candidate performs no automatic retry.

Pure command/policy, decoded metadata and marker-buffer oracles,
wrong-pin refusal before process launch, and witness rejection/atomicity
tests run without media processes or host:

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_guarded_kdenlive_fixture_prepare

A separate approved operator may run this source candidate once in a
fresh nonexistent owner-private fixture path. Use the existing previously
pinned relocated runtime and plan (not an installed fallback):

    CUT_STUDIO_QA_KDENLIVE_FIXTURE_PREPARE=1 PYTHONPATH=.:qa python3 -B -m \
      qa.guarded_kdenlive_fixture_prepare "<new /private/tmp/cut-kden-migration-* root>" \
      "<existing pinned private FFmpeg runtime root>" "<existing pinned runtime plan>" \
      --approve-fixed-fixture-prepare

A successful preparation returns exact source/witness SHA pins for the
previous verify-only candidate. It does not launch Kdenlive. This revised
preparation command has not actually executed; no media, host migration
or new render acceptance is claimed.

#### Actual ordinary MP4 preparation reached the source clock gate

A separate guarded normal-seekable MP4 attempt succeeded at the first
red source encode (5,110-byte synthetic H.264 file) and stopped at the
strict clock-result validator. No source witness, blue source, marker
decode acceptance, or Kdenlive invocation occurred. In a separate
admitted, strict read-only probe of those exact source bytes, the copied
FFprobe reported one 1280×720 H.264 video stream, 30fps, twelve decoded
frames and zero start, timebase 1/30000, duration 12000 ticks and PTS
0 through 11000 in exact 1000-tick increments. No audio stream was
reported. These are limited stream/clock observations, not full source
or fixture acceptance; the prior failed faststart encode cause remains
unproven.

The 7.1 FFprobe JSON contained additional `programs`, `stream_groups`,
`disposition`, and `tags` sections, plus the first-frame empty side-data
record. The source-only validator correction accepts the two additional
inventories only if absent or empty arrays. The command explicitly
suppresses stream disposition/tag values; the parser tolerates only
absent/empty objects or the exact observed neutral fixed synthetic
disposition/tag schema, never arbitrary metadata. Both the observed
metadata shape and empty placeholders have separate pure positive
tests, and nonempty programs/groups, unexpected flags/tags and later
frame side-data placeholders are refused. The exact independent clock,
marker, source pin, no-audio, resource and sandbox checks remain
unchanged. This correction has not been executed against media.

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_guarded_kdenlive_fixture_prepare

#### Actual fixed fixture proof and host preflight result

The corrected ordinary MP4 writer and exact FFprobe auxiliary schema gate
completed on Apple Silicon. Both independently verified silent H.264 sources
have 12 frames at 1280×720/30 fps; decoder PTS 0–11000 inclusive at 1000 ticks
per frame (time base 1/30000), no audio streams, exact per-frame distinguishing
marker/background sample bounds and unchanged copied-runtime file pins. A
private pinned witness was emitted. This is an actual source preparation
proof, not a Kdenlive host acceptance.

In a separate guarded native verify-only invocation against those verified
sources and the pinned existing application, the signature child stopped with
exit status -6 (`childBlocked`) before Kdenlive native verification. Owned
process cleanup was confirmed, and private scratch was retained. No Kdenlive
binary launch, native verify acceptance, rendering, GUI or OTIO import was
confirmed. No broader policy fallback or retry was performed.

Both captured signature streams were empty. Review of the conventional codesign
verify invocation and retained policy yielded no concrete invocation defect;
the cause remains unidentified.

The read-only independent frame schedule test reconstructs the expected
output marker coordinates directly from the native XML track and
inclusive source ranges using a separate decimal frame clock. It checks
six blank timeline frames (black background route), nine video frames
with the following source/color marker centres in pixels, the exact
video lane/audio-hide route, and stock composite track binding:

    black black black red288 red384 red480 red576
    black black black blue192 blue288 blue384 red768 red864

The pure mutation cases reject changed gap/trim, background, lane hiding,
tractor duration, source image enablement and composite routing. An
optional explicitly SHA-pinned retained artifact test additionally
rebuilds the exact native project from the previous independently
verified source witness through the actual Cut Studio OTIO functions,
compares native bytes exactly, verifies the predicted marker schedule,
and rechecks source/witness/project pins. Both tests passed using the
actual retained synthetic data and exact empty template. The schedule is
an XML/source-fixture prediction, not a decoded output or Kdenlive
observation. It neither establishes host acceptance nor closes QA05.

    CUT_STUDIO_QA_KDENLIVE_EMPTY_TEMPLATE="<pinned blank template>" \
      CUT_STUDIO_QA_KDENLIVE_RETAINED_ROOT="<owned synthetic fixture root>" \
      CUT_STUDIO_QA_KDENLIVE_RETAINED_RED="<exact SHA>" \
      CUT_STUDIO_QA_KDENLIVE_RETAINED_BLUE="<exact SHA>" \
      CUT_STUDIO_QA_KDENLIVE_RETAINED_WITNESS="<exact SHA>" \
      CUT_STUDIO_QA_KDENLIVE_RETAINED_PROJECT="<exact SHA>" \
      PYTHONPATH=.:qa python3 -B -m unittest qa.test_kdenlive_native_marker_schedule
