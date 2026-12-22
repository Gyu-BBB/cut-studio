# MC-04 · 원본 타임코드 동기화

멀티캠에서 **타임코드로 동기화**를 누르면, 가장 늦은 원본 시작 타임코드에 맞춰 각 앵글의 소스 인점을 프레임 단위로 제안합니다. 타임코드가 보이는 공통 시작 지점에서 각 미리보기를 함께 탐색한 뒤, 기존 방식으로 앵글 컷을 타임라인에 추가하세요. 추가하기 전에는 프로젝트를 변경하지 않으며, 추가한 컷은 기존 자르기·저장·내보내기 경로를 사용합니다.

조건: 같은 정수 FPS(24·25·30·50·60)의 프로젝트·앵글, 앵글당 최대 3분, 2–4개 MOV·MXF, 원본에 포함된 논드롭 시작 타임코드, 중복·누락 없이 0에서 시작하는 연속 영상 타임스탬프. 원본 태그가 저장되지 않은 항목은 필요 시 다시 가져오세요. 쓰기, 드롭 프레임, 가변·분수 FPS, 자정 넘김, 제각각인 카메라 시계의 교정, 실제 촬영 장치마다 생기는 드리프트 교정은 지원하지 않습니다. 공통 지점이 없거나 지원 범위를 벗어나면 기존 시작점은 그대로입니다. 타임코드는 카메라들이 같은 시계로 기록했다는 전제에서만 의미가 있습니다.

검증: Mac Chrome에서 30fps MOV(ProRes)·MXF(MPEG-2)를 6프레임 차로 가져와 공통 탐색, 잘못된 입력의 무변경, 앵글 컷 저장·재열기 및 실제 MP4의 두 장면 색과 시간을 대조합니다. Python 테스트는 잘못된 프레임 번호, 드롭프레임, 자정, 빈 구간, 비연속 패킷을 검사합니다.

## MC-04: approved timecode suggestion via local MCP

`--approve-multicam-timecode-sync PROJECT ASSET_A SHA_A ASSET_B SHA_B REVISION`
permits one read-only `get_approved_multicam_timecode_sync` request for the
exact saved revision and two ordered registered originals. This mode accepts
short silent ProRes MOV only (up to five seconds, 640×360, 4 MiB each) with
an actual non-drop `tmcd` track. It verifies SHA, native registration, and
the actual MOV timecode before the normal native contiguous video-frame
check. The result contains integer project fps, source frame limits,
normalized source offset frames, the common start clock frame, and shared
frame count. No paths, media contents, or project changes. MXF, fractional
or drop-frame input, midnight wrap, mismatched timecodes, and disjoint
recordings are not supported by this MCP mode.

Mac QA:
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_multicam_timecode_browser.cjs`.
The official SDK and actual browser return [6,0] offsets, [36,36] lengths and
common frame 1,100,166 at 30 fps. The native reopened render verifies the
expected exact source-frame selections via deliberately varying source colors.
The test also refuses disjoint clocks and a saved/registered clock that
disagrees with the actual timecode track.
