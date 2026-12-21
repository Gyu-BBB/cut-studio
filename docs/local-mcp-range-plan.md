# 컷 스튜디오 로컬 MCP: 구간 내보내기 미리보기

기본 MCP 도구 목록은 그대로입니다. 읽기 전용 계획이 필요한 경우에만 로컬 stdio 호스트의 실행 인수에 `--enable-range-plan`을 추가하세요. `--approve-split-copy`와 함께 켤 수 없습니다. 편집기와 설치·설정은 바뀌지 않습니다. 임시 데이터로 시험할 때도 컷 스튜디오 형식의 `projects/`와 `media/` 폴더가 필요합니다.

```sh
.venv-mcp/bin/python -B cutstudio_mcp.py --data-root /절대경로/임시데이터 --enable-range-plan
```

`get_timeline`에서 현재 저장 리비전을 확인하고, 새 도구 `preview_range_render`에 `project_id`, `start_frame`, `end_frame_exclusive`, `preset`, `expected_revision`만 전달합니다. 프레임은 0부터 세며 끝 프레임은 포함하지 않습니다. 예를 들어 30fps에서 [30, 31)은 1프레임, 정확히 1/30초입니다. 고정 프리셋은 `mp4`(H.264/AAC)와 `prores422`(ProRes 422/PCM MOV)입니다. 경로·파일명·원본 JSON·가용성 확인 결과를 클라이언트가 넘길 수 없습니다.

응답은 프레임 범위와 분수 길이, 고정 확장자·코덱·출력 크기, 잠재적으로 기여하는 영상·오디오 클립 수 등 기술 정보만 포함합니다. 파일 경로, 이름, URL, 자산 ID는 보내지 않습니다. 항상 `readiness: metadata_only`, `createdJob: false`입니다. 렌더·작업 생성·작업 대기·프로세스 실행·외부 연결·미디어 본문 읽기를 하지 않습니다.

## 로컬 가용성의 의미

- 시작할 때 같은 데이터 루트의 프로젝트와 미디어 폴더를 각각 디렉터리 핸들로 고정합니다. 지정된 저장 리비전에 포함된 미디어 ID만 조회하며, 미사용 항목도 현재 수동 내보내기 검증 방식과 같이 확인합니다.
- 해당 ID의 로컬 등록 메타데이터(`<id>.json`, 최대 16KiB)를 읽고 종류·길이·오디오 트랙 유무·해상도가 저장본과 같은지 확인합니다. 원본은 앱이 만드는 `<id>.<지원 확장자>` 이름의 비어 있지 않은 일반 파일인지만 확인합니다. 링크·특수 파일·임의 이름·프록시는 원본 증거로 쓰지 않습니다. 미디어가 없으면 `MISSING_SOURCE`, 등록 정보가 맞지 않으면 `SOURCE_METADATA_MISMATCH`입니다. 확인 중 저장 리비전이 바뀌면 `REVISION_MISMATCH`입니다.
- 이 검사는 디코딩·실제 스트림·픽셀·음량·인코더 동작·이후 파일 상태를 보장하지 않습니다. 잠재 기여 수는 최종 출력 측정값이 아닙니다. 계획기가 지원하지 않는 LUT·특정 전환 배치 등은 거절합니다. 실패 후 자동 실행·재시도·파일 변경을 하지는 않습니다.

검증은 실제 MCP SDK로 기본 모드와 옵션 모드를 실행하고, 합성 프로젝트에서 원본 누락·리비전 변경·링크·경로 입력·형식 제한·지원 프레임을 확인합니다. 격리 Mac Chrome에 열린 편집기의 생성 예제로 계획을 조회해도 프로젝트·미디어·내보내기 파일은 변하지 않았습니다. 실제 사용자 데이터나 MCP 등록 설정은 사용하지 않았습니다.

```sh
.venv-mcp/bin/python -B qa/test_mcp_range_plan.py
CUT_MCP_TEST_PYTHON="$PWD/.venv-mcp/bin/python" node qa/test_mcp_range_plan_browser.cjs
```
