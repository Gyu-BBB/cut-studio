# Final Cut Pro FCPXML 영상 컷 가져오기 (XCH-14)

컷 스튜디오에서 원본 영상을 먼저 현재 프로젝트에 가져온 뒤, **교환 → Final Cut 영상 컷 가져오기**를 선택합니다. `.fcpxml` 파일 또는 `.fcpxmld` 번들의 패키지 내용에서 직접 복사한 `Info.fcpxml` 파일을 고릅니다. 번들 폴더 자체나 번들 안의 다른 파일은 읽지 않습니다. FCP 7 XML(xmeml) 메뉴와는 별개입니다.

- FCPXML 1.9–1.14 표기를 가진 UTF-8 문서의 제한된 부분만 지원합니다. 프로젝트 하나, 기본 스토리라인 하나에 있는 `asset-clip` 영상 컷과 중간/앞 빈 구간(`gap`)을 기본으로 옮겨 별도 프로젝트로 저장합니다. 아래 연결 WAV를 포함하지 않으면 무음입니다. 원래 프로젝트는 그대로 유지합니다.
- 지원하는 해상도와 정수 24/25/30/50/60fps만 허용합니다. `1/25s`와 같은 초 값을 정수 분수로 읽어 시퀀스의 `tcStart`를 배치 위치에서, 자산의 `start`를 소스 위치에서 빼고 전체 프레임 위치를 복원합니다. 반 프레임이나 분수 FPS, 드롭 프레임, 명시된 소스와 시퀀스의 서로 다른 FPS, 범위 밖 값은 반올림하거나 바꾸지 않고 거절합니다. 프로젝트의 지원 해상도와 일반 Rec.709·정사각 프로그레시브 범위 밖도 가져오지 않습니다.
- `original-media` 파일명(또는 오래된 `src`/이름)을 이미 추가한 영상의 고유 이름과 비교합니다. 원본 URL을 열거나 다운로드하거나 자동 파일 연결하지 않습니다. 누락, 동일 이름 충돌, 프록시만 있는 자산은 오류로 알립니다. 이미 등록된 소스의 명목 프레임 속도·소스 해상도와 파일에 선언된 속도·크기가 충돌하거나, 영상 스트림의 등록 프레임 수를 컷이 넘으면 가져오기를 중단합니다. 오래된 등록 정보에 없는 값을 추론하거나 실제 원본의 바이트·CFR을 인증하지는 않습니다. 이 수정은 기존 합성 FCPXML의 메타데이터 교차검사로 검증했으며 외부 호스트 검증은 별도입니다.
- 컴파운드·멀티캠, 지원 범위 밖 연결 클립, 추가·비활성 레인, 전환, 영상 효과, 리타이밍, 기본 스토리라인의 별도 오디오 컷, 마지막 검은 구간은 조용히 누락하지 않고 가져오기를 중단합니다. 원래 소스의 음성 및 오디오 역할·믹스, 마커와 기타 메타데이터는 모두 제외합니다. 해당 제외는 저장 전 확인창에 표시합니다. 편집 컷 레이블·타임코드 표시 형식과 렌더 설정은 교환하지 않습니다. 최대 1MB, 영상과 연결 WAV 컷 합계 180개, 30분 범위입니다.
- 전체 프로젝트 교환과 실제 Final Cut Pro 앱에서 만든 프로젝트의 왕복 검증은 이번 범위에 포함되지 않습니다. Apple 공식 문서에 맞춘 합성 FCPXML과 독립 Mac Chrome에서 검증했습니다.

공식 참고: [Apple FCPXML 미디어 샘플](https://developer.apple.com/documentation/professional-video-applications/describing-final-cut-pro-items-in-fcpxml), [시간 속성](https://developer.apple.com/documentation/professional-video-applications/timing-attributes), [FCPXML 번들](https://developer.apple.com/documentation/professional-video-applications/fcpxml-bundle-reference), [Final Cut Pro 릴리스 노트](https://support.apple.com/en-us/102825).

## 확인

- `PYTHONDONTWRITEBYTECODE=1 python3 qa/test_fcpxml.py` (9건) 및 기존 XML(5건)·EDL(6건) 테스트를 통과했습니다.
- `CUT_EDL_APP="$PWD" node qa/browser_fcpxml.cjs` (Mac QA 환경의 독립 Chrome 헬퍼 경로를 `CUT_FCP_HELPER`로 변경 가능): 자동 합성 영상을 가져와 잘못된 전환을 먼저 거절한 다음 실제 파일 선택기로 FCPXML 1.14를 가져왔습니다. 음성·마커 제외 경고, 정확한 간격·소스 프레임, 새 프로젝트 저장·재열기, 원래 프로젝트 유지, 영어 메뉴, 네트워크 경로에 대한 요청 없음까지 확인했습니다.

## 연결 WAV 가져오기 (XCH-14 부분)

FCPXML 1.10–1.14 표기에서 기본 영상 컷 아래에 연결된
`asset-clip lane="-1"`이 오디오 전용 자산을 참조할 때 지원합니다. 기본 영상 컷 하나에 서로 겹치지 않는 WAV 연결 컷 최대 두 개를 지원합니다.
원본 48 kHz PCM16 WAV를 현재 프로젝트에 먼저 가져오면 이름을 비교합니다.
유일한 원본만 연결하며, XML의 URI를 열거나 파일/네트워크에서 찾아오지
않습니다. WAV는 원래 비디오의 내장음과 별도로 편집 가능한 A1 트랙이
됩니다. 영상 소스음은 기존대로 제외됩니다. 역할/서브역할, 볼륨 효과,
출력 라우팅, 이중 레인과 겹치는 연결 컷은 지원하지 않습니다.
해당 WAV 컷은 부모 클립 시간 범위 안에 있어야 하며 시퀀스는 스테레오
48 kHz, WAV는 등록 및 메타데이터로 확인한 1·2채널만 지원합니다.

[Apple 시간 속성](https://developer.apple.com/documentation/professional-video-applications/timing-attributes)의
연결 오프셋은 부모 영상의 소스 시간입니다. 따라서 영상 배치에
(WAV 연결 오프셋 − 영상 소스 시작)을 더해 WAV 배치 시간을 구하고,
WAV 인점은 WAV 자산의 시작 시각을 개별적으로 뺍니다. 각각 프레임 경계여야
하고 WAV 배치는 기존 내보내기가 정확히 표현하는 1ms 경계여야 합니다.
원본 샘플 수나 선언한 길이를 초과하지 않고, 부정확한 경계는 반올림
대신 거부합니다. 총 컷과 길이 한도는 위와 같습니다.

`qa/fixtures/fcpxml-connected-wav.fcpxml`는 [Apple의 공식 1.10 DTD](https://developer.apple.com/documentation/professional-video-applications/document-type-definition)로
`xmllint --nonet --noout --dtdvalid` 검증한 자체 작성 샘플입니다.
Mac Chrome에서 확인창, 별도 프로젝트, 미리보기와 재열기, 없는 WAV 거부를
검증했습니다. 실제 25fps ProRes에서 15프레임 중 첫 2프레임은 검정,
이어 영상이 나오고, 스테레오 PCM은 9,600샘플 무음 후 11,520샘플,
원본 인점 15,360샘플이었습니다. WAV 양 채널의 내부 샘플은 기존
앱의 리미터 메이크업 이득(1/0.97)을 반영한 기대와 16비트 단위 1 이내로
일치했습니다. 이 검증은 다른 편집기에서 연 것이 아닙니다. 기본 영상 컷
내보내기와는 별도로 아래의 영상 + WAV 옵션을 사용할 수 있습니다.

```sh
python3 -B -m unittest qa.test_fcpxml qa.test_fcpxml_export qa.test_fcpxml_connected_wav
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_fcpxml_connected_wav_browser.cjs
```

## FCPXML 영상 컷 내보내기

**교환 → Final Cut 영상 컷 내보내기**로 활성 영상 트랙 하나의 컷과 간격을 저장합니다. 다운로드는 일반 텍스트 `.fcpxml` (1.14)이며 `.fcpxmld` 번들이 아닙니다. 오디오 및 효과 생략이나 이 Mac의 원본 위치가 포함된다는 점을 확인한 뒤에만 파일이 내려받아집니다.

- 프로젝트 시작과 소스 시작을 0초로 두고, 컷 시작·길이·소스 인점과 앞/중간 빈 구간을 프레임으로 계산해 `7/25s`처럼 정확한 분수로 씁니다. 영상 클립끼리 겹치거나 활성 영상 트랙이 여러 개면 내보내기를 중단합니다. 영상 아닌 요소가 이어지는 끝부분의 길이는 따로 보존하지 않습니다.
- 이름은 이미 가져온 원본의 표시 이름을 유지합니다. URI는 컷 스튜디오가 이 Mac의 보관함에 저장해 둔 실제 원본 복사본의 절대 `file://` 주소입니다. 프록시를 쓰지 않으며 파일을 복사, 이동 또는 포장하지 않습니다. 주소는 다운로드 문서에 들어가므로 외부 공유 전 확인하고 다른 장치에서는 원본을 다시 연결해야 할 수 있습니다.
- 한 영상 스트림의 표시/평균 FPS가 타임라인의 지원 정수 FPS(24/25/30/50/60)와 같고 정사각 픽셀·비인터레이스인 영상만 받습니다. 비디오 스트림 길이를 확인하고, 0이 아닌 시작 PTS/내장 타임코드, 회전 메타데이터, HDR·BT.2020, 소스 범위 잘림이 필요한 경우는 명확히 거절합니다. 원본을 내보내기 중 다시 인코딩하지 않습니다. 프레임 속도는 파일의 스트림 메타데이터로 확인하며 전체 영상의 가변 프레임을 분석하지는 않습니다.
- 오디오·믹스, 다른 트랙·정지 이미지·제목, 효과·전환·마커·선택 내보내기 구간은 다른 편집기에 전달하지 않습니다. 이 단계에서 실제 영상이나 소리는 렌더링되지 않습니다.
- Cut Studio → Cut Studio 다운로드/재가져오기는 Mac Chrome에서 검증했습니다. Final Cut Pro가 이 Mac의 애플리케이션 목록에 없어 외부 앱에서 열기·다른 장치 재연결은 검증하지 않았습니다.

추가 QA: `PYTHONDONTWRITEBYTECODE=1 python3 qa/test_fcpxml_export.py` 5건, 기존 FCPXML 가져오기 9건·FCP 7 XML 5건·EDL 6건. 실제 Chrome: `CUT_EDL_APP="$PWD" node qa/browser_fcpxml_export.cjs`. 취소 시 다운로드 없음, 파일 선택기로 다운로드 XML 재가져오기 시 미디어 ID 및 각 컷의 프레임 시작/길이/소스 인점 일치, 원래 저장 프로젝트의 바이트 유지, 새 프로젝트 재열기와 영어 메뉴 검증.

## 선택식 FCPXML 영상 + WAV 내보내기 (XCH-14 부분)

별도 **Final Cut 영상 + WAV 내보내기**는 Apple 공개 DTD로 검증한
FCPXML 1.10을 만듭니다. 기존 **Final Cut 영상 컷 내보내기**의
FCPXML 1.14 및 오디오 제외 경고는 바뀌지 않습니다. 새 옵션을
선택하면 이 Mac의 영상과 WAV 경로만 XML에 기록하고 미디어 파일은
포함하지 않는다는 안내가 나타납니다. 공유 전 경로를 확인하세요.

단일 영상 트랙과 오디오 트랙 하나를 지원합니다. 영상 컷 각각의 범위 안에
완전히 들어오는 서로 겹치지 않는 연결 WAV를 최대 두 개까지 처리합니다. 겹치거나 범위를
벗어난 컷, 트랙 뮤트/솔로/게인, 클립 레벨 변경, 페이드·효과,
부정확한 WAV 형식·채널·샘플 범위, 밀리초 경계가 아닌 위치는
거절합니다. 영상 소스에 내장 오디오가 있으면 먼저 음소거해야
합니다. 거절된 WAV를 영상 전용 다운로드로 자동 대체하지
않습니다. 영상 효과·마커 등의 기존 제외 항목은 확인창에
표시합니다. WAV 자산은 부모 영상의 소스 시간 좌표에 대응하는
lane −1 연결 컷입니다. Cut Studio는 재가져오기 때 XML URI를
열지 않고 이미 등록한 미디어만 다시 연결합니다.

```sh
PYTHONPATH=.:qa python3 -B -m unittest qa.test_fcpxml_export_wav
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_APPLE_FCPXML_DTD=/path/to/Apple-FCPXML-1.10.dtd \
  node qa/test_fcpxml_wav_roundtrip_browser.cjs
```

실제 Mac Chrome에서 두 파일 다운로드를 확인하고, WAV 포함
파일은 Apple의 공식 1.10 DTD로 오프라인 검증했습니다. 영상 전용은
1.14 및 WAV 제외 경고가 유지됐습니다. WAV 포함 파일을 다시 가져와
시작점·인점·길이·등록 미디어 ID를 비교하고 새 작업을 다시 열었습니다.
별도 ProRes 출력의 15개 디코딩 영상 프레임과 48 kHz 스테레오 PCM
28,800샘플은 왕복 전후 바이트가 같았습니다. 이 비교는 오디오 효과
교환을 뜻하지 않습니다. Final Cut Pro 앱, 다른 기기에서의 재연결,
원본 라이브러리 보존은 검증하지 않았습니다.

### 한 영상 컷 안의 두 WAV 연결 컷

[Apple의 스토리 요소](https://developer.apple.com/documentation/professional-video-applications/story-elements)과
[1.10 DTD](https://developer.apple.com/documentation/professional-video-applications/document-type-definition)에
따라 같은 영상 컷 아래 두 개의 `asset-clip lane="-1"`을 기술합니다.
연결 오프셋은 각각 부모 영상의 소스 시간 기준으로 쓰며, 하나의 로컬
A1 트랙에서 시각순으로 유지합니다. 서로 다른 WAV도 됩니다. 겹치는
두 컷, 세 번째 연결 컷, 다른 레인, 부모 영상 범위를 벗어난 클립은
변경 없이 거절합니다.

```sh
CUT_STUDIO_QA_FCPXML_TWO_WAV=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
 CUT_STUDIO_APPLE_FCPXML_DTD=/path/to/Apple-FCPXML-1.10.dtd \
 node qa/test_fcpxml_wav_roundtrip_browser.cjs
```

실제 Mac Chrome에서 서로 다른 두 48 kHz PCM16 WAV의 등록·별도
프로젝트 저장, 1.10 다운로드의 DTD 검증과 다시 가져오기·재열기를
확인했습니다. 25fps에서 재가져오기 전후 ProRes의 영상 15프레임과
스테레오 PCM 28,800샘플이 일치했습니다. 두 번째 소스는 타임라인
샘플 [26,880,28,800), 원본 시작 샘플 5,760으로, 이전 컷과의
사이 구간이 무음이고 내부 샘플이 예정한 원본 위치에 있는 것을
비교했습니다. 기존 단일 WAV와 WAV 없는 내보내기는 별도 경로로
유지합니다. 실제 Final Cut Pro 실행 검증은 하지 않았습니다.

### FCP 7 xmeml private MCP relink proof (XCH-01)

This is FCP 7 XML (xmeml v5), not modern FCPXML. With a private
`mcp-render-output` directory, the local operator may start the normal stdio
server with `--approve-fcp7-relink-export PROJECT_ID ASSET_ID REVISION SOURCE_SHA256`.
The only new tool takes the exact project ID, asset ID and saved revision. It
publishes one 0600 XML with no overwrite, returns an opaque output ID, cut
count and a manual-relink flag, and never returns XML or paths.

The bounded slice covers a single 720p30 track, up to four non-overlapping,
frame-aligned 1× cuts from one private native registered MP4 no larger than
2 MiB or one second, with matching 30 fps H.264 packet clocks and stereo
48 kHz AAC-LC. Timeline end is at most 60 frames. Source path, labels and
IDs are replaced by synthetic aliases; the sole URI is
`file:///Cut-Studio-Relink/source.mp4`, a placeholder not read by Cut Studio.
For native import, register the exact original with basename `source.mp4`
before importing. The destination project should not contain other assets
with that name. The same actual XML writer creates native and MCP files.
No titles/effects/markers/transitions, mixed/fractional rates, detached audio
tracks, arbitrary file paths, or Adobe desktop verification are included.

Focused QA: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_fcp7_relink_browser.cjs`
with `CUT_STUDIO_MCP_QA_PYTHON` set to the official SDK environment.

### FCP 7 xmeml approved MCP linked import (XCH-02)

Stage one prior canonical XCH-01 relink artifact as
`mcp-media-import/<32-lowercase-hex-approval-id>.xml` (0600, at most 32 KiB).
All three input/project directories must be owner-private. The operator starts
the local stdio server with
`--approve-fcp7-relink-import APPROVAL_ID ASSET_ID XML_SHA256 SOURCE_SHA256`.
The client supplies only the approved token. The existing registered source must
match the exact hash and the same short stereo H.264/AAC profile verified by
XCH-01. Native XML import is invoked with separate linked audio enabled and
only that registered source mapped; no XML URI is opened. Canonical XML is
checked by exact regeneration before importing. The result is one newly named
private 0600 project containing editable reciprocal video/audio links. The
receipt contains its ID/revision and counts, never paths or source/XML bytes.
No generic third-party xmeml, effects, arbitrary paths, Adobe desktop
verification or in-place updates are covered.

Focused actual Mac QA: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_fcp7_import_browser.cjs`
with the official-SDK interpreter set using `CUT_STUDIO_MCP_QA_PYTHON`.

### Approved synthetic title and audio levels xmeml (XCH-05)

The local operator supplies `--approve-fcp7-title-gain APPROVAL_ID PROJECT_ID ASSET_ID REVISION WAV_SHA256 FIXTURE_TITLE_SHA256`.
The tool `export_approved_fcp7_title_gain` accepts only that token. It accepts
the literal built-in synthetic title defined in the implementation and its
exact SHA, never arbitrary saved text. The exact saved 720p30 project must
contain one static title using supported font, size, color and alignment,
and one ≤1-second canonical registered mono PCM16/48 kHz WAV clip with
frame-aligned source/record coordinates and ordinary constant non-unity
Audio Levels gain. The title is only written into the private test artifact,
not returned by MCP.

Native xmeml v5 stores the title generator and audio gain. Project/track/clip
IDs and labels are replaced with generic aliases, and the only media URI is
`file:///Cut-Studio-Relink/source.wav` (manual relink; never read as a path).
For native import, register an identical copy named `source.wav` in a
separate project before importing. One private 0600 XML is published without
overwrite; no original/project modification, XML bytes, text, path or hash in
the receipt. Masks, styled/moving text, arbitrary filters, third-party
generators or Adobe host interoperability are not supported by this scope.

Focused Mac Chrome and official SDK: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_fcp7_title_gain_browser.cjs`
with `CUT_STUDIO_MCP_QA_PYTHON` pointing to the official SDK environment.
The native UI exported and reimported both native and private MCP XML. The
built-in title's exact static layout and 0.42 gain, source-in, duration and
track placement were preserved after save/reopen. All eight full decoded RGB
frame hashes and 12,800 stereo PCM sample frames matched original/exported
and imported native project renders; independent black/title frame boundaries
and original source × 0.42 gain (with native 0.97 master limiter level
compensation) also matched.
