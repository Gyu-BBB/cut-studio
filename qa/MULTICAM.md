# 멀티캠 검증

맥 미니의 통합 앱 소스를 임시 데이터 폴더와 독립 Chrome 프로필에서 실행했다. 사용자의 원본은 읽거나 변경하지 않았다.

- 2–4개 영상 앵글을 고른다. 각 소스의 어느 지점에서 공통 시계 0초가 시작하는지 수동으로 지정한다.
- 시작점 0.000초/0.200초로 설정한 두 영상을 공통 0.500초에서 탐색하자 각 Chrome 영상이 0.500초/0.700초에 위치했다.
- 공통 0.500초에서 두 번째 앵글을 선택하고 편집 길이를 1.200초로 지정했다. 저장 결과는 타임라인 0–0.500초와 0.500–1.200초, 각 소스의 시작점 0.000초/0.700초였다.
- 두 클립은 한 번의 실행 취소로 사라지고 한 번의 다시 실행으로 돌아왔다.
- 표준 MP4 내보내기를 실행했다. 파일을 디코딩해 타임라인 0.250초/0.850초의 중심 RGB는 각각 91/51/82와 9/80/95로 확인했다.
- 한국어와 영어 도구 이름 전환을 확인했으며 브라우저 스크립트 오류는 없었다.

미리보기는 음소거되며 내보내기에서 선택한 앵글의 음성이 따라온다. 고정 오디오 트랙은 [MC-05 안내](MULTICAM-FIXED-AUDIO.md)를 확인하세요. 나중에 전체 앵글 묶음을 유지하는 전용 멀티캠 클립은 포함하지 않는다. 대상 트랙의 삽입 범위에 이미 클립이 있으면 덮어쓰지 않고 추가를 막는다. 시간창이 겹치는 부분만 사용한다.

## MC-03 오디오로 동기화

멀티캠 창에서 **오디오로 동기화**를 누르면, 각 영상의 처음 45초 안에서 공통 소리를 찾아 기준 영상 대비 ±8초 이내의 오프셋을 제안한다. 로컬 FFmpeg와 오디오 상관 비교를 사용한다. 음성이 없는 경우, 짧거나 조용한 경우, 반복 소리로 둘 이상의 위치가 비슷하거나 여러 앵글의 일치 위치가 불확실하면 기존 값을 그대로 둔다. 성공해도 숫자를 수동으로 조정할 수 있다. 긴 영상에서의 장치 간 드리프트 보정, 대화와 배경음 분리, 네트워크 분석은 하지 않는다.

- 실 AAC 합성 입력의 지연 0/+470/−250ms, 서로 다른 음량과 약한 잡음에서 정규화된 시작점 250/720/0ms 검출. 기준 영상 순서를 바꿔도 위치 일치.
- 무음, 오디오 없는 파일, 반복 비트, 서로 다른 신호는 자동 제안하지 않았다.
- 통합 앱의 격리 Chrome에서 세 앵글의 30fps 화면 시작점 0.266667/0.733333/0초를 확인. 한 앵글을 무음으로 교체한 뒤 다시 눌러도 세 시작점 모두 그대로 유지됐다. 이후 수동 0.300초 수정도 동작했다. 모델 설치나 원본 변경 없음.

원본 타임코드 동기화의 범위와 검증은 [MC-04 안내](MULTICAM-TIMECODE.md)를 확인하세요.

## MC-02: initial switch-list placement with local MCP

`--enable-multicam-insert-preview` previews exact saved source and
timeline frame geometry. The operator can authorize one copy with
`--approve-multicam-insert-copy PROJECT TRACK PLAN_JSON REVISION`.
The plan contains `startFrame`, `durationFrames`, two `angles` with
`assetId` and `offsetFrame`, and two or three `switches` with relative
`frame` and the 1-based `angle`. The first switch is at frame zero and
later switches must advance and alternate. The whole requested duration
must fit both source windows. The target track must be unlocked and empty
over the insertion, with no overwrite/ripple. Maximum insertion is 120 frames.

`apply_approved_multicam_insert_copy` only accepts the exact approved
project, target track, structured plan and saved revision, creating a new
private native project with editable persisted angle group and ordinary
video cuts. The original project/media remain untouched. Audio follows the
selected angle exactly like the native default. This does not authorize
automatic synchronization, per-angle audio routing, fixed audio, or
reselection of an already existing cut.

Mac QA:
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_multicam_insert_browser.cjs`.
The native browser builds A→B→A. The official SDK runs against saved
metadata with no media directory. Both real exports decode to the same
33 picture frames and same audio samples, independently checked for
red/blue/yellow and 350→550→350 Hz in the respective cut windows.

## MC-03: approved native audio-sync suggestion via local MCP

`--approve-multicam-audio-sync PROJECT ASSET_A SHA_A ASSET_B SHA_B REVISION`
enables one `get_approved_multicam_audio_sync` request for the exact saved
project revision and operator-selected ordered pair. The mode copies only
the two private registered original MP4s to temporary staging, verifies both
SHA approvals before probing, then runs the same native shared-audio matcher
used in the browser. It only supports short H.264/AAC sources (1.6–5 seconds,
up to 640×360, 2 MiB each). Timing is rounded to project frames like the native
dialog. Returned fields are fps, normalized frame offsets in the approved
order, and the native match score. No media content, name, path, copy or
project changes are returned. Silence or weak/ambiguous alignment yields no
offset. This is not drift correction or a guarantee of synchronization.

To reproduce:
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_multicam_audio_sync_browser.cjs`.
The two original synthetic clips share irregular events with a separately
constructed 0.300 seconds delay. UI and real SDK both find frames [0, 9]
at 30 fps with confidence 0.914. The reopened 72-frame browser export
demonstrates changed picture selection at the expected source time; decoded
audio on both sides independently matches the shared reference clock with
correlation above 0.999. The test also checks silence, approval refusal,
one-shot access, and byte-unchanged original project and source files.
