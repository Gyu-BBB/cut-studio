# MED-13: 승인된 번호 PNG 시퀀스 등록

로컬 운영자가 소유한 데이터 폴더의 기존 `projects`, `media`,
`mcp-media-import` 디렉터리에 0700 권한이 필요합니다. 승인 ID는 32자리
소문자 16진수입니다. 입력 PNG를 `<ID>-0001.png`, `<ID>-0002.png` 순서로
놓고 권한을 0600으로 설정합니다. 2~4장 모두에 대해 계산한 SHA-256을
번호순의 JSON 배열로 전달합니다.

```sh
python cutstudio_mcp.py --data-root /absolute/private/data \
  --approve-png-sequence APPROVAL_ID 24 '["first-sha256","second-sha256"]'
```

도구 `apply_approved_png_sequence`에 같은 `approval_id`만 전달합니다.
지원 범위는 장당 512 KiB 및 320×180 이하의 동일한 짝수 크기,
불투명 8비트 비인터레이스 RGB/그레이스케일 PNG, 24 또는 30fps입니다.
추가 청크, 알파, 애니메이션, JPEG·TIFF·EXR은 이 승인 경로에서 제외합니다.
파일 누락·링크·해시 불일치는 등록하지 않습니다. 원본 PNG는 변경하지 않고
네이티브 QTRLE MOV, 브라우저용 H.264 미리보기, 등록 정보를 기존 파일 위에
덮어쓰지 않고 기록합니다. 등록 문서가 마지막에 게시되며 충돌 시 새 파일만
회수합니다. 응답은 등록 ID, 프레임 수, fps, 크기만 포함합니다.

편집기 **등록 미디어 연결 → 영상**에서 그 ID로 시퀀스를 추가합니다.
격리 Mac Chrome 24fps 세 장의 검사에서 원본 순서·각 RGB 픽셀, 미리보기,
저장·재열기 및 역순으로 고른 일반 시퀀스와의 내보내기 일치를 확인했습니다.
