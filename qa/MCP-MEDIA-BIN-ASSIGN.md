# MED-04: 승인된 미디어 폴더 분류

기본 MCP 모드에는 분류 도구가 없습니다. 운영자가 개인 로컬 저장소,
저장된 프로젝트 ID·리비전, 미디어 ID, 현재 존재하는 목적 폴더 ID를
정확히 승인합니다.

```sh
python cutstudio_mcp.py --data-root /absolute/private/data \
  --approve-media-bin-assign-copy PROJECT_ID ASSET_ID FOLDER_ID REVISION
```

같은 인수를 `apply_approved_media_bin_assign_copy`에 전달합니다. 한 세션에
한 번만 승인되며 원본은 바뀌지 않습니다. 바뀌는 항목은 새 프로젝트 ID와
해당 미디어 ID에 연결된 폴더뿐입니다. 실제 파일은 열거나 이동하지 않고,
응답에서도 미디어 이름, 폴더 이름, 경로를 돌려주지 않습니다. 같은 폴더,
존재하지 않는 대상, 정식 저장 형식이 아닌 미디어 분류, 변경된 저장
리비전은 거절합니다. 폴더 생성·삭제·검색이나 여러 미디어 동시 분류는
이번 MCP 범위가 아닙니다.

격리 Mac Chrome에서는 승인 사본에서 한국어·유니코드 이름 검색 및 초기화,
폴더 분류, 저장·재열기, 타임라인 참조 및 미디어 원본 바이트 유지, 직접 UI에서
분류한 결과와의 일치를 검증합니다.
