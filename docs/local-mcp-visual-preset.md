# 로컬 MCP 효과 프리셋 저장 (FX-04)

`--enable-native-visual-preset-preview`로 현재 저장본의 클립이 컷 스튜디오 프리셋 저장 범위에 있는지 확인할 수 있습니다. 정확히 승인하려면 로컬 서버를 `--approve-native-visual-preset SOURCE_ID CLIP_ID TRACK_ID REVISION` 모드로 시작한 뒤 같은 값으로 `apply_approved_native_visual_preset`을 호출합니다.

응답의 `exportId`는 파일을 찾기 위한 ID입니다. 파일은 MCP 데이터 폴더의 운영자 소유 0700인 `mcp-render-output`에 `<exportId>.cutpreset.json`으로 한 번만 생성됩니다. 반환값에는 프리셋 원문, 파일 경로, 원본 이름이 포함되지 않습니다. 생성된 파일은 컷 스튜디오의 **컷 스튜디오 JSON 가져오기** 메뉴에서 다른 클립에 다시 적용할 수 있습니다.

일반 SDR 사진·영상 클립에서 컷 스튜디오의 선명하게 하기, 포스터화, 반전(좌우·상하), 회색조로 구성된 효과 1~4개만 지원합니다. 지원하는 효과의 설정과 순서, 켜짐·꺼짐 상태는 그대로 저장합니다. 최소 하나는 켜져 있어야 합니다. 앱의 기존 시각 프리셋이 다루는 기본 위치·크기·밝기 등의 설정도 함께 적용됩니다. LUT, 외부 플러그인, 링크, 마스크, 애니메이션과 Premiere 프리셋은 이 MCP 경로에서 지원하지 않습니다. 원본 프로젝트와 미디어는 바뀌지 않습니다.
