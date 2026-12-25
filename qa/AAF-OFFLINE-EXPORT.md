# XCH-12 · 오프라인 AAF 컷 기록

프로젝트의 **오프라인 AAF 컷 내보내기**는 편집 시각과 원본 식별자만 기록합니다. 무음 영상 트랙 하나와 별도 48kHz PCM16 WAV 트랙 하나에서 트랙당 최대 두 원본과 일반 영상 최대 네 컷·모노 WAV 최대 네 컷을 받습니다(L/R 분리 스테레오 내보내기는 영상 최대 두 컷). 프로젝트는 24/25/30fps이며, 영상은 사전에 연속 프레임을 검증한 같은 FPS의 짧은 BT.709 H.264 원본이어야 합니다. WAV 역시 단일 모노/스테레오 PCM16 트랙의 정확한 샘플 수가 일반 파일 등록 과정에서 확인돼 있어야 합니다. 이전에 등록한 WAV에 이 정보가 없다면 원본을 다시 가져와야 합니다.

영상은 프레임 단위, 오디오는 48kHz 샘플 단위로 소스 시작점과 컷 길이를 저장합니다. 트랙 앞과 컷 사이의 공백을 유지하고, 오프라인 소스 전체 길이가 있어 앞뒤 여유를 계산할 수 있습니다. 타임코드는 프로젝트 FPS를 따르는 0 시작 논드롭입니다. 별도 로컬 [pyaaf2 환경](AAF-INSPECTOR.md)이 필요하며, 새로 설치하지 않습니다.

명시적으로 동의한 뒤에도 실제 미디어, 원본 이름, 파일 경로 또는 링크 주소는 AAF에 넣지 않습니다. 대상 편집기에서 원본을 수동 연결해야 하며, 특정 외부 편집기가 이 오프라인 구조를 받아 준다고 검증한 것은 아닙니다. 효과, 레이어, 음량·솔로·음소거, 전환, 마커 및 선택 구간이 있으면 생략하여 내보내지 않고 거부합니다. 오디오 시작이 현재 믹서의 밀리초 단위와 일치하지 않아 샘플 위치가 달라질 때도 거부합니다.

```sh
CUT_STUDIO_AAF_PYTHON="/absolute/optional/aaf-venv/bin/python" \
  CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_aaf_export_browser.cjs
```

Mac Chrome에서 25fps 영상의 오프셋 2·길이 11·소스 시작 4·원본 길이 25프레임, WAV의 오프셋 5760·길이 17280·소스 시작 9600·원본 길이 48000샘플을 실제 AAF에 기록한 후 공식 pyaaf2 API로 확인했습니다. 같은 프로젝트의 MP4 화면 첫 컷 위치와, ProRes MOV의 실제 PCM에서 컷 바깥이 무음이며 컷 내부 샘플 위상·길이가 원본과 일치하는지 확인했습니다(모노→스테레오 기본 레벨 반영, 최대 차이 3/32768). AAF에 경로·미디어 데이터가 없고, 기존 원본과 프로젝트가 그대로였으며, 미지원 일곱 건과 동의 누락은 파일을 만들지 않았습니다.

## 선택형 AAF 타이밍 대조 CSV

같은 내보내기 창에서 AAF를 저장한 뒤 **AAF 타이밍 CSV 받기**를
누르면, 마지막으로 내보낸 AAF의 정확한 바이트를 기존 로컬 오프라인
검사기로 다시 읽어 CSV를 만듭니다. 앱 타임라인의 표시 문자열을
그대로 복사하는 방식이 아닙니다. 이 파일은 자동으로 내려받지 않으며,
다른 내보내기를 시작하거나 창을 닫으면 이전 파일과의 연결을 지웁니다.

영상은 프레임, 오디오는 48 kHz 샘플 단위로 기록합니다. 영상·음성의 컷마다 한 행에 레코드/원본의 시작과 종료 미포함 위치, 길이, 원본 전체
길이, 사용 구간 양옆의 여유, 컴포지션 프레임 수와 FPS, AAF 전체의
SHA-256이 들어갑니다. 원본 이름·경로, 미디어 바이트, 프로젝트 이름,
자산 ID와 AAF 내부 연결 ID는 복사하지 않습니다. SHA-256으로 해당
AAF 파일 쌍을 확인할 수 있지만, 별도로 받은 영상/WAV가 동일 원본인지
확인하거나 AAF를 대상 앱에 연결하는 파일은 아닙니다.

맥 Chrome 테스트에서는 실제 저장된 AAF 파일의 SHA-256과 두 CSV
행이 일치했습니다. 영상 레코드 [2,13), 원본 [4,15) 프레임, 오디오
레코드 [5760,23040), 원본 [9600,26880) 샘플을 별도 파일 검사와
기존 PCM 검증에 대조했습니다. 요청 전 CSV가 없고 창을 다시 열면
버튼이 비활성화되는 것도 확인했습니다. Adobe/Avid 테스트는 아닙니다.


## 동일 원본에서 잘라낸 두 컷

같은 원본에서 두 컷을 쓰는 경우에도 영상·WAV 각각 한 트랙으로, 트랙마다 한두 개의
효과 없는 컷이 겹치지 않아야 합니다. 두 컷 사이의 공백은 AAF Filler로
저장하고, 동일한 소스 연결을 공유합니다. 같은 소스에서 서로 떨어진
원본 구간을 사용해도 시작 프레임/샘플과 앞뒤 여유를 각 컷마다 그대로
표시합니다. 단순 오프라인 AAF 원본 연결 화면에서도 컷을 각각 표시하며,
원본 두 개를 사용자가 확인한 뒤 새 프로젝트에 모든 컷을 넣습니다.
여러 동종 트랙과 겹치는 컷은 지원하지 않습니다. 당시 초기 검증
범위는 트랙당 두 컷이었고, 현재 일반 트랙의 네 컷 확장은 아래에 기록합니다. 프로젝트 원본·경로·미디어는 AAF/CSV에 넣지 않습니다.

```sh
export CUT_STUDIO_AAF_PYTHON="/absolute/optional/aaf-venv/bin/python"
python3 -B -m unittest qa.test_aaf_multicut_metadata
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_aaf_two_cuts_browser.cjs
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_QA_AAF_METADATA_ONLY=1 node qa/test_aaf_export_browser.cjs
```

24/25/30fps의 실제 AAF에서 영상 프레임과 48kHz 샘플 값이 모두
일치했습니다. Mac Chrome의 25fps 시험에서는 160×90 테스트 영상과
WAV를 새로 등록해, AAF 내부 선행·중간 공백과 각 컷의 스팬, CSV 4행,
수동 승인 후 새 프로젝트에 4개 컷의 위치·길이·소스 시작이 옮겨진
결과를 확인했습니다. 기존 단일 컷과 CSV도 재검증했습니다. 이 시험은
영상 합성 출력이나 Adobe/Avid 앱에서의 왕복을 실행한 것이 아닙니다.


## 서로 다른 두 원본을 사용하는 컷

초기 두 컷 검증에서는 한 컷씩 서로 다른 원본에서 가져오는 경우도
허용했습니다. 현재 일반 영상 트랙당 네 컷 범위에서도 원본은 두 개까지입니다. 예를 들어 영상의 첫 번째 컷은 `video-1`, 두 번째 컷은
`video-2`로 표시됩니다. WAV의 `audio-1`, `audio-2`도 같은 방식입니다.
번호는 그 AAF에서 타임라인 순으로 처음 등장하는 원본에 붙인 임시
표시일 뿐, 원본 파일의 이름이나 내용에서 추측한 값이 아닙니다.

수동 연결에서 각 번호에 **서로 다른 등록 파일**을 지정하고 다시
확인해야 합니다. 그 선택은 검사한 AAF의 SHA-256에 묶습니다. 여러
원본을 같은 파일로 지정하거나, 영상과 WAV를 바꾸거나, 전체 프레임
또는 샘플 수가 맞지 않으면 새 프로젝트를 만들지 않습니다. 길이가
같은 파일을 골랐다고 내용도 같다는 뜻이 아니므로 원본 선택은
사용자가 확인해야 합니다. 여러 원본이 있는 경우 타이밍 CSV에
`source_key`도 포함됩니다.

```sh
CUT_STUDIO_QA_AAF_DISTINCT_SOURCES=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1   node qa/test_aaf_two_cuts_browser.cjs
```

서로 다른 색과 음을 내는 단 1초의 합성 원본 4개(같은 프레임·샘플
수)로 확인했습니다. AAF에는 트랙마다 구분된 소스 참조와 앞·중간
공백이 있고 경로·로케이터·미디어 데이터는 없었습니다. 일부러
다른 번호에 파일을 지정하면 승인대로 반영되고, 같은 파일을 두
번호에 연결하거나 미디어 종류가 틀리면 거절됩니다. 실제 Chrome에서
네 컷을 연결해 저장한 뒤 다시 열어 각 클립의 원본 ID, 위치, 길이,
원본 위치가 그대로임을 확인했습니다. 외부 편집기나 영상 렌더는
이 시험에 포함되지 않습니다.

## 내보내기 전 읽기 전용 교환 점검

**프로젝트 교환 → 프로젝트 교환 사전점검**에서 **AAF** 또는
**AAF · L/R**을 고르면 현재 프로젝트를 실제 AAF에 사용하는 컷 계획
검증기로 먼저 확인합니다. 영상·오디오 컷 수, 수동 원본 재연결 및 미디어와
경로가 들어가지 않는 한계를 표시합니다. 효과·믹스·레이어·마커 등 보존할 수
없는 구성이 있으면 내보낼 수 없다고 알리며, 정보를 빼고 저장하지 않습니다.

점검 자체는 작업기 설정 경로와 실행 권한만 읽습니다. 작업기를 실행하거나
AAF를 생성하지 않으며, pyaaf2 설치 상태, 작업기의 실제 동작 및 다른 편집기의
호환은 확인하지 않습니다. 실제 내보내기에 필요한 사용자의 동의도 그대로입니다.

```sh
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin \
  CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_aaf_migration_preflight_browser.cjs
```

로그인이나 사용자 미디어 없이 작은 합성 H.264 및 WAV를 등록합니다.
실행된 흔적을 기록하도록 만든 테스트용 작업기로 사전점검이 이를 실행하지
않는지 확인합니다. 일반 모노·분리 스테레오 컷 계획, 잘못된 스테레오 원본,
밝기 변경이 실제 내보내기에서도 거부되는지, 실행 권한 없는 작업기, 원본과
프로젝트가 변하지 않고 출력 파일이 없는지를 Chrome에서 확인합니다.

## Composition timecode (integer NDF relink/re-export)

The supported offline AAF profile now preserves a nonzero **CompositionMob**
Timecode Segment start at 24, 25 or 30 fps non-drop-frame. The timecode
TimelineMobSlot remains zero-origin, with integer edit rate matching the
picture slot and exact composition length. The segment's Start is a label
for timeline frame zero, not a cut delay or a source timecode. Timecode
must stay within one 24-hour day; drop-frame, rollover and mismatched rate
are refused. The accepted data type/property interpretation is documented in
the [AAF Object Specification Timecode table](https://aafassociation.org/html/specs/AAFSpecDR4.pdf#page=156).

The explicit relink dialog and subsequent AAF export label show the origin
(or omit the label for ordinary zero-origin projects). The saved native
project retains a separate frame count and rate; elapsed timeline positions,
source trims and ordinary video/audio outputs remain unchanged. Re-export
writes the exact Timecode Start and known NDF type back to a CompositionMob
slot. The timing report appends `composition_start_frame_ndf` for the nonzero
origin only, keeping zero-origin CSV columns unchanged. This does not add
container timecode to ordinary MP4/MOV exports or convert the origin into
other interchange formats. No source locators, essence, Adobe/Avid host
behavior or general timecode metadata are implied.

A separate pyaaf2 fixture defines `01:02:04:03` at 25 fps (93,103
absolute composition frames), with leading video/audio gaps. The actual Mac
browser test relinks approved registered files into a new project, reopens
and saves it, checks both UI labels and the CSV, and independently inspects
the re-exported AAF Timecode fields and original video frames/audio samples.
Decoded native MP4 and PCM MOV confirm that source and elapsed cut timing
did not move. It also refuses drop-frame, an inconsistent timecode rate,
one-frame past 24-hour rollover and a mismatched stored project rate.

    CUT_STUDIO_AAF_PYTHON=/absolute/path/to/pinned/pyaaf2/python CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
      CUT_STUDIO_QA_AAF_RELINK=1 CUT_STUDIO_QA_AAF_NDF_ORIGIN=1 \
      nice -n 18 node qa/test_aaf_export_browser.cjs

## Optional original package identity on re-export

For a supported ordinary offline AAF with up to two silent video originals
and up to two mono PCM16 WAV originals, manual relinking can retain the AAF's original
MasterMob and SourceMob IDs and each referenced slot in app-local project
metadata. Position, duration, handles and timing stay independent of those
identifiers. Other source structures, including paired stereo, do not enable this option.
All originally bound sources must still be used: a subset does not silently
retain identities.

On re-export, **Keep the relinked AAF source identifiers** is initially off.
Default exports continue to mint new identifiers. Enable it deliberately to
reproduce the original material links in another offline AAF. Existing AAF
IDs can correlate the two files. The app only enables preservation for the
same manually relinked registrations; replacing a source with another
registration of identical format and length does not pass. User selection
still determines which original file to relink: no content-identity
verification against the original editing application is possible without
its media. The stored IDs are not locators or file paths and the extended
bindings are not added to inspection/CSV or MCP output. No essence or
locators are written. Preservation cannot make an offline AAF automatically
attach media in an external editor, and is not an Adobe/Avid/Resolve test.

The independent pyaaf2 composition fixture uses nondefault source/target
slots 11 and 7. With the above Mac browser invocation and
`CUT_STUDIO_QA_AAF_REFERENCE_BINDING=1`, the test verifies exact original
IDs and slot references only for the approved export, fresh IDs for ordinary
export, exact handles on both, refusal of same-shape substitute media, and
actual decoded native edit length and audio timing.

### Local MCP exact approved offline export

`--approve-aaf-offline-export APPROVAL_ID PROJECT_ID REVISION VIDEO_ID VIDEO_SHA256 AUDIO_ID AUDIO_SHA256`
enables only `export_approved_aaf_offline` for the exact saved project revision,
operator-selected media digests and one private 25fps picture cut plus one short
mono PCM16 WAV cut. The source clocks, anonymous native AAF output and timing
are checked by the existing pinned local worker. No essence, locator, original
source ID/UMID, user label, path, raw document or digest appears in the receipt.
The file is stored as an opaque, owner-only AAF in the private MCP output root.
Manual relink remains necessary; actual Avid/Adobe host interoperability is not
claimed. The official SDK/browser test compares both exports, reimports, all 13
full decoded video hashes and 24,960 stereo PCM sample frames on synthetic data.

## 일반 영상 트랙 최대 네 컷 (ordinary only)

표준 Picture Sequence의 SourceClip 및 프레임 단위 Filler 경로를
일반 영상 트랙 한 개에서 최대 네 개의 컷으로 확장합니다. 기존 두 원본
한도, 위치·원본 시작·길이·샘플 정렬 검사, 중복 원본 번호 및 겹친 영상
컷 거절을 그대로 유지합니다. 두 원본을 교대로 선택한 컷도 각 원본의
전체 프레임 크기와 수동 연결 번호를 정확히 표시합니다. 모노 WAV 네 컷과
함께 최대 여덟 컷을 기록하며, 타이밍 CSV도 컷별 여덟 행을 반환합니다.
L/R 분리 스테레오의 영상 두 컷 한도와 좁은 MCP 승인 가져오기·내보내기
프로필은 변경하지 않았습니다. 영상 효과·전환·원본 로케이터 또는 내장
미디어는 이 범위에서 추가 지원하지 않습니다.

실제 고정 pyaaf2 1.7.1의 합성 메타데이터에서 24/25/30fps 각각,
서로 다른 두 영상 원본과 두 모노 WAV 원본, 총 여덟 컷의 선행·중간
빈 구간, 원본 프레임·48 kHz 샘플 좌표, 소스 번호, 전체 컴포지션 길이를
네이티브 계획·수동 연결·재출력으로 왕복 비교했습니다. 다섯 컷과 세
원본, 잘못된 수동 연결/겹침 및 페어 스테레오 범위 확장을 거절합니다.
순수 CSV 검사에서 여덟 행의 정확한 좌표와 여유, 다섯 영상 컷·L/R
영상 네 컷·겹침·원본 범위 초과 거절을 확인했습니다. 입력은 합성
메타데이터이며 실제 앱 HTTP/브라우저/렌더/Adobe/Avid 호스트 및 MCP
실행을 확인한 시험은 아닙니다.

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_aaf_four_picture_cuts qa.test_aaf_multicut_metadata
    node qa/test_aaf_picture_timing_csv.cjs

### Separate guarded eight-cut native HTTP witness candidate

A dedicated `CUT_STUDIO_QA_GUARDED_AAF_FOUR_HTTP=1` opt-in selects the
fixed `qa/guarded_aaf_four_http.py` witness. Previous trailing-Filler and
single-direct-cut profiles and their evidence remain unchanged; none of the
three profiles can substitute evidence for another. Existing owner-private
metadata witness catalog, loopback Seatbelt, owned process group and
idle/resource limits are reused without relaxing thresholds. No media
registration/decoding, browser, render, external editor or MCP execution.

The separate pyaaf2 author creates one synthetic Picture and one mono Sound
Sequence with four non-contiguous cuts each, one original per lane,
independent synthetic MasterMob/SourceMob IDs and non-default slot numbers,
25fps/48 kHz exact clocks, and a separate nonzero NDF origin of 375 frames.
Read-only native check and approved manual relink, explicit save/reopen and
explicit reference-preserving re-export must retain all eight exact cuts,
source references and composition length. An independent typed oracle checks
actual canonical AAF Sequence/Filler/SourceClip records, source spans and
absent locators. Six independently authored invalid fifth-cut, third-source,
fade, channel-routing, source-overrun and sample-alignment variants must fail
both check and plan routes. Input AAFs, metadata witness bytes, prior and
new saved-project inventory must remain unchanged except the explicit save.

Pure tests (no server, pyaaf2 worker or media process launched):

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_guarded_aaf_http qa.test_guarded_aaf_direct_http qa.test_guarded_aaf_four_http

Actual native HTTP candidate: use the existing exact owner-private pyaaf2
interpreter (`CUT_STUDIO_AAF_PYTHON`) from an owned disposable worktree, set
`CUT_STUDIO_QA_GUARDED_AAF_FOUR_HTTP=1`, and run
`PYTHONPATH=.:qa python3 -B -m qa.guarded_aaf_four_http`. Guard denial or a
failed proof is not retried automatically. The source tests do not establish
actual HTTP acceptance. This reference-preserving witness deliberately uses
one original per lane; those earlier typed metadata tests exercise two
originals per lane without claiming reference-preserving export there. The
new multi-original reference scope is documented below.

## 선택형 두 원본 식별자 보존 (ordinary only)

일반 오프라인 영상/모노 WAV 트랙별 원본 최대 두 개의 `MasterMob` 및
`SourceMob` UMID와 슬롯 번호를 명시적 수동 원본 연결 후 프로젝트에
유지합니다. 기존 트랙당 한 원본의 저장 형식은 그대로이며, 두 원본인
트랙은 정확히 두 항목의 목록으로 저장합니다. 영상 2·오디오 1 같은
혼합 구성도 가능합니다. 로케이터/원본 이름/미디어는 읽지 않으며,
내용이 같은지 추론하지 않습니다. 최초 확인 보고에는 이 추가적인
원본 연결 필드가 공개되지 않습니다.

타임라인에서 컷 순서를 바꾸어 최초 등장하는 원본 번호가 바뀌더라도
사용자가 명시적으로 선택한 **등록 원본 ID**로 연결을 확인하여 각
UMID·슬롯·원본 범위를 그대로 기록합니다. 동일한 원본 전체 집합이
계속 사용되어야 하며, 일부 원본을 빼거나 같은 길이의 다른 등록 파일로
바꾼 경우에도 식별자 보존 출력을 거절합니다. 한 원본이라도 정확한
참조 조건에 맞지 않으면 부분적으로 보존하지 않습니다. 중복 등록 ID,
중복 UMID, 불일치 슬롯/원본 길이, 잘못된 목록 구조를 거절하며 생성
작업기도 참조하지 않는 식별자나 범위 밖 원본 번호를 거절합니다.
선택란은 여전히 기본적으로 꺼져 있고 일반 내보내기는 새로운 UMID를
생성합니다. L/R 분리 스테레오 및 좁은 MCP 승인 프로필은 확장하지
않았습니다.

고정 pyaaf2 1.7.1의 독립 합성 AAF 작성기와 실제 결과의 객체 구조를
읽는 별도 검사기로 영상/오디오 원본 2+2, 2+1, 1+2, 기존 1+1 구성,
각 여덟 컷의 정확한 타임라인/원본 좌표와 편집률, 공백, NDF 시작값,
서로 다른 슬롯 번호와 UMID를 확인했습니다. 컷 순서 변경 후에도
원본별 참조를 유지하며, 길이가 같은 원본에서는 사용자가 반대로
지정한 연결을 따릅니다(자동 원본 확인이 아님). 일반 내보내기의 새
UMID, 중복·선택 오류·부분 보존·대체 원본 거절도 검사했습니다. 이
시험은 메타데이터와 네이티브 계획/검증기이며 실제 앱 HTTP, 브라우저,
미디어 등록/디코딩/렌더링, MCP 실행 또는 Adobe/Avid 호스트를 새로
검증하지 않습니다.

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_aaf_multi_reference_binding

### Separate guarded native multi-reference HTTP witness candidate

`CUT_STUDIO_QA_GUARDED_AAF_MULTI_REFERENCE_HTTP=1` selects a fourth fixed
witness, `qa/guarded_aaf_multi_reference_http.py`, without changing the prior
three opt-ins or evidence. The same existing private pinned AAF interpreter,
loopback Seatbelt, owned-process/session cleanup, idle and resource limits
apply. The separate server owns only a new metadata-only witness catalog
and never reads/decodes real media or opens the user's project.

The independent typed AAF author writes two ordinary video and two mono
WAV source reference chains, four cuts per lane, explicit synthetic UMIDs,
non-default distinct original slot numbers and NDF origin 500. Read-only
native check and explicit `X-AAF-Sources` manual mapping are followed by
save/reopen. A separate edited copy changes first-use source order on both
lanes without changing the selected registered originals. Reference-preserving
native export is checked by an independent typed pyaaf2 oracle for each cut's
exact source/slot chain and timeline/original clocks. A normal unchecked
export must mint eight new source/master IDs. Duplicate/wrong-span maps,
missing originally bound source and malformed duplicate UMID export requests
must all fail without changing the input AAF, four source witness entries,
prior project, imported project or separately saved edited copy.

Pure fixed-profile, geometry, mock-header and synthetic metadata-catalog
checks (no HTTP, AAF worker, browser, media, or render launch):

    PYTHONPATH=.:qa python3 -B -m unittest qa.test_guarded_aaf_http qa.test_guarded_aaf_direct_http qa.test_guarded_aaf_four_http qa.test_guarded_aaf_multi_reference_http

Actual native HTTP acceptance is separate, via the existing exact owner-private
pyaaf2 interpreter (`CUT_STUDIO_AAF_PYTHON`), the new explicit opt-in and
`PYTHONPATH=.:qa python3 -B -m qa.guarded_aaf_multi_reference_http` only in a
quiet owned disposable worktree. No automatic retry or guard weakening.
The pure source checks do not establish actual HTTP, browser, host,
media registration/decoding/renderer, or MCP acceptance.

### Native audio-only AAF (explicit, bounded)

Select the audio-only checkbox in the AAF export dialog (or
`audioOnly:true` alongside the normal offline acknowledgment). Select
`AAF · Audio only` in exchange preflight to inspect the same exact planner
without writing anything. This is not an automatic fallback: the previous
ordinary and paired-stereo export profiles retain their existing behavior.

The new native profile accepts exactly one ordinary audio track with one
registered 48 kHz mono PCM16 WAV original and one or two hard cuts at 25fps.
Cut starts and source trims must be on the 1920-sample frame grid; leading
and interior gaps are retained. Overlap, fades, effects, gain changes,
markers, export ranges, other tracks, stereo and reference-preservation
options are refused. An explicit valid NDF composition start is retained;
no picture track is synthesized. The AAF file contains a Sound Sequence
and Timecode slot only, with canonical offline source links, no locators or
essence; original reference identities are not retained in this profile.

The existing relink dialog recognizes that exact native audio-only file
shape, presents only its registered mono WAV source selector, and creates
an editable audio track with the exact sample ranges and optional NDF
origin. Timing CSV has sound rows only. A trailing filler beyond the last
cut is not silently dropped. Unknown or unrepresentable AAF structures
are refused. Existing MCP import/export remain in their earlier strict
picture-plus-sound scopes; this is a native-only feature.

Independent pinned pyaaf2 1.7.1 metadata-only tests authored Sound/Timecode
without the Cut Studio writer, relinked to an owned synthetic registered
mono metadata record, changed one cut, wrote the native AAF and inspected
every resulting sample range/gap and the missing picture slot with an
independent typed oracle. Original input remained unchanged. Wrong clock,
sub-frame start, channel routing, trailing filler, missing/drop timecode
and extra slot were refused. Existing integer-clock two-lane tests and
pure JS timing CSV checks passed. No real media, rendering, actual browser,
HTTP lane, MCP SDK, Adobe/Avid/DAW host, or third-party application
compatibility is established by these metadata tests.

A separate opt-in guarded native HTTP metadata witness is prepared (not run
as part of the source change):

```sh
CUT_STUDIO_AAF_PYTHON=/private/tmp/cut-aaf-qa.<existing-owned-id>/venv/bin/python \
CUT_STUDIO_QA_GUARDED_AAF_AUDIO_ONLY_HTTP=1 PYTHONPATH=. \
/opt/homebrew/bin/python3 -B -m qa.guarded_aaf_audio_only_http
```

It uses the existing inherited AAF HTTP guard, exact configured worker,
owned process group, loopback-only policy, unchanged thresholds and cleanup
rules. It stages one nonplayable mono metadata witness, never a media
decoder or user project. An independently authored AAF is checked, mapped,
saved/reopened, edited as a separate native project, preflighted, re-exported
and inspected with an independent typed sound/timecode oracle. Sub-frame and
trailing gap inputs, stale revision, wrong map, old anonymous two-lane mode
and mixed mode options are refused while the original project, fixture
source and authored AAF remain unchanged. Fixed proof explicitly says no
media registration/decoding, rendering, browser, MCP or Adobe host.
Only its pure policy/command/fixture evidence tests have been run; no actual
HTTP service or guarded fixture execution is claimed.
