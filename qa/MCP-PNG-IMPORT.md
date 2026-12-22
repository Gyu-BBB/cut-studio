# MED-02: 승인된 투명 PNG 등록

기본 MCP 모드에는 등록 도구가 없습니다. 운영자가 선택한 로컬 데이터 폴더에서
같은 사용자가 소유한 0700의 `projects`, `media`, `mcp-media-import`가 있어야
합니다. 입력은 0600의 `mcp-media-import/<ID>.png`이며 ID는 32자리 소문자 16진수입니다.

```sh
python cutstudio_mcp.py --data-root /absolute/private/data \
  --approve-png-import APPROVAL_ID SOURCE_SHA256
```

같은 `approval_id`를 `apply_approved_png_import`에 전달하면 세션당 한 번
파일을 등록합니다. 입력 전체 SHA-256과 등록 바이트가 같아야 하며 기존 파일을
덮어쓰지 않습니다. 응답은 등록 ID와 너비·높이뿐입니다. 이후 편집기에서
**등록 미디어 연결 → 이미지**를 선택해 ID를 붙여 넣습니다. 파일 또는 목록을
미디어 탐색 기능으로 모델에 제공하지 않습니다.

지원 범위는 8 MiB, 1920×1080 이하, 비인터레이스 RGBA8의 정지 PNG입니다.
CRC·종료·청크 배열과 해제된 행 크기를 확인하고, 실제 RGBA를 디코딩해
불투명하지 않은 픽셀이 있는지 검사합니다. 이 좁은 초기 경로는 ICC·텍스트
등 부가 청크, 팔레트·APNG·16비트·불투명만 있는 입력을 거절합니다.
일반 파일 선택기를 통한 PNG 가져오기 범위는 바뀌지 않습니다.

검증은 합성 PNG 2개로 원본 바이트와 브라우저에서 두 트랙 합성을 확인하며,
저장/재열기 후 배경을 켰을 때와 껐을 때 일반 가져오기 결과와 모든 내보낸
RGBA 픽셀을 비교합니다.
