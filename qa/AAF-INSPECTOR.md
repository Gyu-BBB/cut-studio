# XCH-11 · 읽기 전용 AAF 검사

미디어 패널의 **AAF 구조 검사**에서 단일 컴포지션의 트랙 편집률(원래 분자·분모), 원점과 길이를 볼 수 있습니다. 일반 SourceClip 또는 SourceClip과 Filler만 있는 단순 시퀀스의 A/V 컷은 각 트랙 내부 오프셋·길이와 원본 슬롯 기준 시작값을 표시합니다. 타임코드 트랙의 시작 프레임, 명목 FPS, 드롭 여부를 별도로 표시합니다. 중첩·전환·효과·Pulldown이 있는 트랙은 뒤 컷의 위치를 추정하지 않습니다.

소스 경로 문자열은 읽거나 반환하지 않습니다. 단순 내부 Mob 참조만 최대 4단계 확인해 위치 정보 존재 여부를 보고합니다. 소스 파일이나 URL을 열지 않고, 프로젝트를 바꾸거나 실제 가져오기/미디어 재연결을 하지 않습니다. 따라서 편집기 왕복·AAF 내보내기·외부 Adobe 앱 확인은 지원하지 않습니다.

## 선택적으로 검사기 설정

[AMWA의 AAF를 구현한 MIT 라이선스 pyaaf2](https://github.com/markreidvfx/pyaaf2)의 고정 버전 1.7.1을 별도 가상환경에 설정한 경우에만 사용합니다. 검사 요청으로 설치를 시작하지 않습니다. 파일은 4 MiB 이하, 컴포지션 하나, Mob 512개, 슬롯 32개, 단순 컴포넌트 총 256개 이하로 제한됩니다. CFB 디렉터리와 스트림 선언 크기를 확인한 뒤 임시 디렉터리의 별도 읽기 작업을 실행합니다. CPU 3초, 벽시계 5초, 한 번에 한 작업입니다. 별도 프로세스이지만 OS 네트워크 샌드박스를 설정하는 기능은 아닙니다.

```sh
test_dir="$(mktemp -d)"
python3 -m venv "$test_dir/venv"
"$test_dir/venv/bin/python" -m pip install -r requirements-aaf.txt
curl -fsSL 'https://raw.githubusercontent.com/markreidvfx/pyaaf2/08dcc3dfe823ea5781db1cb657d9c2606557fcdc/tests/test_files/test_file_01.aaf' -o "$test_dir/upstream.aaf"
CUT_STUDIO_AAF_PYTHON="$test_dir/venv/bin/python" CUT_STUDIO_AAF_FIXTURE="$test_dir/upstream.aaf" \
  CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_aaf_inspector_browser.cjs
```

일반 실행 시에는 신뢰할 수 있는 가상환경 Python 절대 경로를 `CUT_STUDIO_AAF_PYTHON`으로 전달해야 합니다. 설정을 바꾸지 않은 기존 앱은 AAF 검사기 미설정 안내만 표시합니다.

Mac Chrome에서 생성한 표준 AAF의 30000/1001 영상 2컷, 48000/1 오디오 1컷, 참조 ID/슬롯, 빈 구간과 DF 시작 프레임 107892를 확인했습니다. [업스트림의 고정 실제 AAF 샘플](https://github.com/markreidvfx/pyaaf2/blob/08dcc3dfe823ea5781db1cb657d9c2606557fcdc/tests/test_files/test_file_01.aaf)에서는 12트랙과 원본 23976/1000을 보고했고, 중첩 영상·효과 오디오 트랙을 단순 컷으로 표시하지 않았습니다. 원본과 프로젝트/미디어/출력에 변경 없음, URL 접근 감시 0건, 잘못된 파일·초과 크기·잘린 컨테이너 거부를 검증했습니다. 바이너리는 저장소에 넣지 않습니다.

### 컷 스튜디오 오프라인 AAF의 수동 재연결

**오프라인 AAF 원본 연결**은 컷 스튜디오 [오프라인 AAF 출력](AAF-OFFLINE-EXPORT.md)의 정확한 단순 구조만 지원합니다. 단일 컴포지션 내 24·25·30fps 무음 영상 트랙 하나와 48kHz PCM16 WAV 트랙 하나, 트랙당 검증된 원본 최대 두 개·일반 영상 및 모노 WAV 각각 최대 네 컷, 필요 시 선행·중간 빈 구간 및 정수 NDF 타임코드를 허용합니다(L/R 분리 스테레오 구조는 영상 최대 두 컷). 미디어 로케이터 및 내장 미디어가 있으면 읽거나 가져오지 않고 파일을 거부합니다. 일반 AAF 구조 검사 기능과 달리 전환·효과·중첩 또는 이보다 폭넓은 소스 구조를 변환하지 않습니다.

현재 프로젝트 미디어에 이미 등록된 원본을 각각 직접 선택해야 합니다. 영상은 동일한 검증된 CFR과 전체 프레임 수, WAV는 정확한 전체 샘플 수가 일치해야 합니다. 길이가 같다고 파일 내용이 같다는 뜻은 아니며, 사용자가 원본을 확인하고 동의한 뒤에만 진행합니다. 처음 검사한 AAF와 적용할 AAF가 동일한지 파일 해시를 다시 확인합니다. 선택·취소·실패는 프로젝트를 저장하지 않으며, 적용 시 기존 프로젝트에는 손대지 않고 현재 캔버스 크기의 새 프로젝트를 만듭니다.

```sh
CUT_STUDIO_AAF_PYTHON="/absolute/optional/aaf-venv/bin/python" \
  CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_QA_AAF_RELINK=1 node qa/test_aaf_export_browser.cjs
```

Mac Chrome에서 컷 스튜디오의 실제 AAF 출력물을 받아 수동 연결, 별도 저장·재열기, 편집점에서 브라우저 미리보기와 MP4/ProRes 출력을 확인했습니다. PCM은 샘플 단위 위치와 위상을 비교했고, 다른 FPS 영상이나 길이가 맞지 않는 WAV, 미디어 로케이터가 포함된 파일, 확인하지 않은 파일·변경된 파일 해시는 거부했습니다. 외부 편집기 또는 일반 AAF의 가져오기 호환은 확인하지 않았습니다.

### Approved offline AAF relink via MCP (XCH-11)

With the existing pinned AAF metadata worker (`CUT_STUDIO_AAF_PYTHON`), start
local stdio using `--approve-aaf-offline-import APPROVAL_ID AAF_SHA256 VIDEO_ID VIDEO_SHA256 AUDIO_ID AUDIO_SHA256`.
The human stages the owner-private 0600 `mcp-media-import/<token>.aaf` and
approves two particular already registered sources. The tool
`import_approved_aaf_offline` receives only the approved token. No client
paths, AAF bytes, filenames, locator resolution or media extraction.

MCP scope: one locator/essence-free offline AAF of at most 512 KiB, one 25 fps
picture cut and one mono 48 kHz PCM16 audio cut, integer relative cut timing
with zero composition origin, and independent source proof. The compatible
sources are silent 320×180 BT.709 H.264 CFR MP4 and canonical PCM16 mono WAV,
both at most one second. Source clocks and digests are verified from pinned
private inputs prior to native relink. The exact native importer saves a
new owner-private 720p25 project without writing to the source media,
metadata or original project. Its receipt exposes only the new project
ID/revision and cut counts. The native browser AAF support is broader; this
mode does not imply general AAF handling, other NDF origins, extra cuts,
effects, paired stereo or Adobe/Avid host compatibility.

Focused actual Mac QA: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_aaf_import_browser.cjs`
with both official MCP SDK and pinned AAF worker interpreter settings.

#### 오프라인 컷 가져오기 손실 방지

일반 오프라인 AAF의 SourceClip(컴포지션 컷 및 MasterMob 원본 연결)에
FadeIn/Out 또는 ChannelIDs/MonoSourceSlotIDs 필드가 붙어 있으면 가져오기를
거절합니다. CompositionMob의 기본 Fade 필드와 중복 슬롯 ID도 동일하게
거절합니다. 해당 AAF 필드를 현재 타임라인에 보존하지 못하므로 조용히
삭제하고 일반 컷으로 바꾸지 않습니다. 기존 지원 범위인 별도 표준
MonoAudioGain 및 MonoAudioDissolve는 그대로입니다.

고정 pyaaf2에서 합성 메타데이터 전용 AAF를 작성·변형하여 일반 컷의
재연결 계획과 7가지 거절 사례를 확인했습니다. 실패할 경우 등록 원본
조회나 프로젝트 검증도 시작하지 않습니다. 실제 미디어 렌더나 Adobe/Avid
호스트 검증을 의미하지 않습니다.

#### 짧은 일반 트랙의 후행 빈 구간

일반 영상·오디오 두 트랙 중 실제 마지막 컷이 먼저 끝나는 트랙에만
기존 컴포넌트 개수·프레임 정렬 조건 안에서 한 개의 후행 Filler를
허용합니다. 해당 빈 구간은 다른 트랙의 실제 마지막 컷이 끝나는
컴포지션 길이 이내여야 합니다. 원본 연결 확인 화면에서 프레임 또는
48 kHz 샘플 단위의 빈 길이를 별도로 표시하며 네이티브 타임라인에는
같은 공백을 암묵적으로 유지합니다. AAF 재출력 시 Filler 레코드 자체는
생략하지만 기존 컷 좌표·원본 범위·편집률·전체 길이는 유지됩니다.
양쪽 마지막 실제 컷 이후의 전체 빈 구간, 프레임 미정렬 공백,
스테레오 페어, 기존의 전환 후 Filler 거절 조건과 좁은 MCP 승인 프로필은
확장하지 않습니다.

고정 pyaaf2의 자체 AAF 메타데이터에 한 개의 Filler를 추가해 영상 1건,
오디오 2건의 네이티브 검증 및 AAF 재출력에서 정확한 타이밍을 비교했고,
전체 길이를 늘리거나 프레임에 맞지 않는 3건을 거절했습니다. 미디어
렌더링 및 실제 Adobe/Avid 호스트는 시험하지 않았습니다.

### Separate bounded native HTTP acceptance candidate

The opt-in `qa/guarded_aaf_http.py` runs only on Apple Silicon in an owned
`/private/tmp` disposable worktree with the existing loopback Seatbelt and
owned-process/resource guards. It requires an explicitly selected, already
installed owner-private `cut-aaf-qa.* / venv/bin/python` (no installation),
resolving to the existing Homebrew interpreter. The app's actual AAF parser
and exporter continue to require pyaaf2 1.7.1. A private synthetic metadata
catalog holds only two labeled non-playable witness byte files, not registered,
probed, or decoded media. No browser, FFmpeg, ordinary user project, MCP SDK,
Adobe host, or render request is used.

The fixed candidate checks the native HTTP AAF export, an actual typed AAF
mutation adding a 7,680-sample final Sound Filler under a ten-frame 25fps
composition, read-only check and approved relink plan, explicit save/reopen,
and re-export with exact integer source/timeline offsets and source lengths.
Four typed fade/channel routing mutations must be rejected by both check and
plan routes with fixed reason `offline`. The source witnesses, prior project,
imported saved project and input AAFs are checked unchanged. The re-export
uses the canonical implicit blank lane (not the original explicit Filler).
Only a complete ordered fixed proof, clean process ownership and temp cleanup
can pass. The pure tests exercise the evidence parser, fixture geometry and
bounds without launching HTTP, pyaaf2 or any media process. Actual execution
of this candidate is separate and not claimed by these source tests.

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_guarded_aaf_http

A separate operator with the existing exact private AAF environment can
execute the guarded candidate explicitly by setting `CUT_STUDIO_AAF_PYTHON`
to that private interpreter and `CUT_STUDIO_QA_GUARDED_AAF_HTTP=1`, then running
`PYTHONPATH=.:qa python3 -B -m qa.guarded_aaf_http` in the disposable worktree.
A guard denial or failed proof is not retried automatically. No media, paths
of user files, or raw worker/HTTP output appear in the sanitized result.

### Actual bounded native HTTP acceptance (0.164.0)

The actual guarded Mac test passed using the existing pinned pyaaf2 worker.
Two exact picture/audio cuts were exported, checked, planned without writes,
saved, reopened and re-exported with original integer source/timeline clocks.
The 7,680-sample trailing audio Filler was represented by the canonical implicit
blank; four typed loss cases were refused on both check and plan routes.
Source witness bytes, input AAFs, prior project and saved-project inventory
remained unchanged, kernel loopback and owned-process/temp cleanup passed.
The fixture used synthetic metadata-only witnesses: actual media registration,
decoding, rendering, browser, MCP and Adobe/Avid host were not newly verified.

#### 일반 AAF 트랙의 직접 단일 SourceClip

일반 오프라인 Picture/Sound 타임라인 슬롯에 한 개의 `SourceClip`이
`Sequence` 없이 직접 지정된 경우도 타임라인 0에서 시작하는 단일 컷으로
가져올 수 있습니다. 기존 길이·프레임 정렬·원본 슬롯 및 소스 범위 검사와
페이드/채널 라우팅/타임코드 손실 거절은 동일합니다. `directSourceClipLanes`
보고 필드와 한국어/영어 확인 문구로 해당 트랙을 명시합니다. 재출력은
기존의 표준 단일 컷 Sequence로 정규화하며, 명시적으로 원본 식별자 보존
옵션을 선택하면 기존 MasterMob/SourceMob과 슬롯 참조도 유지합니다.
기존 좁은 MCP 승인 프로필은 새 보고 필드를 허용하지 않으며,
페어 스테레오 또는 트랙 음량 OperationGroup 구조도 확장하지 않습니다.

실제 고정 pyaaf2 1.7.1의 자체 AAF 메타데이터만 편집한 집중 시험에서
24/25/30fps를 각각 영상·양쪽·오디오 직접 컷으로 변형해 정확한 타임라인·
원본 프레임/48kHz 샘플 좌표·길이 및 원본 참조의 네이티브 검증/재출력을
확인했습니다. 7개 손실·범위·클럭 오류와 페어 스테레오 구조 변경은
등록 원본 조회 전 거절되며, 입력 AAF 바이트는 변경하지 않았습니다.
실제 미디어 등록/렌더링, 브라우저/HTTP, MCP 실행 및 Adobe/Avid 호스트는
이 시험 범위에 포함하지 않습니다.

### Separate guarded native direct AAF HTTP witness candidate

A separate `CUT_STUDIO_QA_GUARDED_AAF_DIRECT_HTTP=1` opt-in selects only
`qa/guarded_aaf_direct_http.py` and its fixed fixture. The original trailing
Filler profile and proof fields are unchanged and cannot satisfy the direct
profile (or vice versa). It uses the same existing private AAF interpreter,
loopback Seatbelt, owned process group, idle/resource limits, and private
metadata-only witness catalog. No browser, media registration/decoding,
render, Adobe/Avid or MCP execution is permitted by this test scope.

The fixture authors a 25fps locator-free AAF independently of the app's
exporter: direct Picture/Sound SourceClips, fixed synthetic MasterMob and
SourceMob UMIDs, non-default original slot numbers, distinct source ranges,
zero relative timeline offsets and a separate NDF origin of 250 frames.
The native check and approved relink preview must be read-only. Save/reopen
must retain two exact native clips, reference IDs and slots, and the origin.
The explicit reference-preserving native export must have the same integer
clocks and reference chain; a separate typed pyaaf2 oracle checks canonical
one-item Sequence wrappers, leaf spans and absent locators. Six independently
authored malformed fade/routing/range/alignment/origin/zero-length variants
must fail both native check and plan. Input AAFs, source witness and prior/new
saved project inventory are hash-checked unchanged. Success requires the
fixed ordered evidence plus verified owned process/temp cleanup.

Pure evidence/geometry/profile/syntax tests (no native, AAF worker, or media
launch):

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_guarded_aaf_http qa.test_guarded_aaf_direct_http

An operator may execute the distinct bounded candidate only from a disposable
worktree using the existing exact owner-private pyaaf2 interpreter, setting
`CUT_STUDIO_AAF_PYTHON` and `CUT_STUDIO_QA_GUARDED_AAF_DIRECT_HTTP=1`, then
`PYTHONPATH=.:qa python3 -B -m qa.guarded_aaf_direct_http`. No automatic retry.
The source/pure tests do not establish an actual HTTP acceptance result.

### Authored slot state and auxiliary descriptor loss refusal

The pinned local pyaaf2 1.7.1 AAF class model (MobSlot,
TimelineMobSlot, EssenceDescriptor, CompositionMob) declares
optional physical track routing, per-slot MarkIn/MarkOut/UserPos,
SubDescriptors and an alternate composition Rendering reference. The
ordinary offline writer does not serialize these declarations and relink
does not model their semantics; they must not be silently discarded.
Ordinary picture/mono and audio-only profiles now refuse explicitly
authored physical track numbers or slot edit state on composition,
master, source and timecode slots. Canonical absent properties remain
accepted. The supported paired stereo profile retains its exact explicit
physical L/R 1/2 requirement, but refuses extra slot edit state. This does
not reject descriptive slot names or alter ordinary timing.

Offline ImportDescriptor and paired MultipleDescriptor/PCMDescriptor
continue to refuse nonempty Locators and now also refuse nonempty
SubDescriptors, including unrepresented nested essence/channel
declarations. Empty optional vectors remain acceptable. An authored
alternate composition Rendering reference is refused rather than
substituted for the cut graph.

Pure mock graph tests cover actual ordinary/audio-only inspector traversal
at every composition/master/source/timecode position, canonical absence and
empty vectors, and exact paired stereo physical declaration/refusal helpers.
This prevents silent data loss; it is not expanded AAF host compatibility.
No actual worker, media, SDK or host was launched for the light tests.
The data-only relink tests invoke the native check/relink planner around
an explicitly constructed graph adapter. The canonical ordinary and
audio-only cuts retain exact timing and the authored-state/descriptor
refusals occur before any asset selection, post-check callback or project
validator. All asset metadata and validation are synthetic fakes; this
does not establish actual parser-worker, registration, host or file
round-trip behavior. No optional subprocess/typed-writer test entrypoint
is included here. The separate strict native typed worker remains held
pending a reviewed, authorized execution path and a successful typed
receipt; a prior unexplained failure must not be retried blindly.

The paired PCM16/24 descriptor checks also refuse the optional declared
container/codec/compression, lock, audio reference level, electrospatial
formulation, dialog normalization, sequence offset, channel assignment and
all peak-envelope metadata/data fields. The parent MultipleDescriptor
refuses its unrepresented ContainerFormat, CodecDefinition and LinkedSlotID.
The PCM channel LinkedSlotID, bit depth, channel count, block alignment,
byte rate and sample clocks remain exact supported mappings. Explicit
optional declarations (including zero/false values) are not treated as
absence; a peak-envelope stream is refused without opening it. Canonical
absent optional declarations and empty Locator/SubDescriptors vectors
remain supported.

Separate pure fake-object tests traversal of the actual paired stereo
inspector with both PCM16 and PCM24, every listed optional descriptor
field on one or both channels, the parent descriptor fields and the
mapped PCM LinkedSlotID. No actual AAF worker/strict native lane was
executed; actual typed descriptor validation remains held until an
authorized existing strict execution lane is available. These checks
prevent loss; they do not expand compatibility or assert host behavior.


### Fixed trusted synthetic graph proof (not a typed AAF proof)

The exact graph-only witness binds the seven known product/test sources,
reads stable owner regular files by no-follow descriptors, and verifies
whole-file SHA-256 before and after the run. It loads those bytes into
memory with only the two literal product sibling spec calls authorized;
no worktree or SDK/package search path is added. Its trusted Python audit
disallows process, socket, write and arbitrary file reads, including an
unexpected real aaf2 import. It performs native inspect/check/relink over
a fake object graph and a fixed literal sentinel (not an AAF byte
stream), synthetic selected metadata and identity validator, no media,
file parser, typed writer or actual registration.

Closed proof: four ordinary canonical profiles (both audio-only/AV, with
absent/empty optional descriptor vectors), 52 ordinary inspector plus 52
relink refusal cases before any asset/read/validator/post-check callback,
four paired canonical PCM16/24 profiles, 108 paired PCM authored-field
refusals, six parent descriptor refusals, two wrong LinkedSlotID
refusals and 48 paired slot-state refusals. The explicit graph oracle
tests both lanes and both bit depths; it does not derive its case list
from the product refusal set. Output explicitly leaves typed
serialization, actual worker, actual project validation/registration,
host, browser, MCP and OS containment false.

Candidate source-only; a separate approved quiet-window run on the
exact reviewed worktree is required. The old failed native typed lane
has not been retried. Do not substitute this data-only result for a
typed proof. No automatic retry or general SDK entrypoint.
