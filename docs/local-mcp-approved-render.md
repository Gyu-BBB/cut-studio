# 컷 스튜디오 로컬 MCP: 승인한 합성 구간 렌더 실험

기본 MCP는 여전히 읽기 전용입니다. 아래 실험은 **직접 생성하거나 신뢰할 수 있는 합성 테스트 미디어만** 쓰는 별도 Mac 프로세스입니다. 원래 편집기의 사용자 데이터 폴더나 다운로드 영상은 쓰지 마세요. MCP 클라이언트 등록, HTTP, 외부 모델, 파일 업로드, 원격 제어, 웹 편집기 연결을 설정하지 않습니다.

1. 별도의 임시 데이터 폴더 아래 운영자 소유, 권한 `0700`의 `projects/`, `media/`, `mcp-render-output/`을 준비합니다. 저장본과 미디어 등록부는 앱의 네이티브 형식이어야 합니다. 파일명은 앱이 만든 짝인 `<자산 ID>.json`과 `<자산 ID>.mp4`만 허용합니다. 준비 없이 직접 확인하려면 아래 자가 테스트가 자체 합성 폴더를 생성·정리합니다.
2. 읽기 전용 구간 계획으로 프로젝트 ID, 최신 저장 리비전과 구간을 먼저 확인합니다. 구간은 0부터 세며 끝 프레임은 포함하지 않습니다. **하나의 구간만** 승인하는 별도 호스트를 실행합니다. 분할 복사와 읽기 전용 구간 미리보기 플래그를 함께 켤 수 없습니다.

   ```sh
   .venv-mcp/bin/python -B cutstudio_mcp.py --data-root "$FIXTURE_ROOT" \
     --approve-range-render "$PROJECT_ID" "$START_FRAME" "$END_EXCLUSIVE" mp4 "$REVISION"
   ```

3. 로컬 호스트의 `render_approved_range`에 승인이 끝난 `project_id`, `start_frame`, `end_frame_exclusive`, `preset: "mp4"`, `expected_revision`을 그대로 전달합니다. 동기 실행 중 백그라운드 진행률 조회나 취소 도구는 없습니다. 작업이 끝날 때까지 기다린 뒤, 출력 ID로 `mcp-render-output/<출력 ID>.mp4`를 엽니다. 실제로 인코더가 실행되면 성공 여부와 무관하게 해당 프로세스의 승인은 소모됩니다. 승인을 상시 등록하거나 자동 재시작하지 마세요.

## 무엇이 되고, 무엇이 안 되는가

- 고정 1280×720/30fps H.264/AAC MP4만 지원합니다. 프로젝트 전체는 3초, 요청 구간은 2초, 비디오 클립은 4개, 자산은 3개 이하입니다. 한 원본은 최대 6초·16MiB, 출력은 최대 16MiB입니다. Apple Silicon Homebrew의 로컬 `/opt/homebrew/bin/ffmpeg`를 쓰며 인코더 실행을 20초로 제한합니다. 이 경로에 있는 프로그램과 운영자 계정/호스트를 신뢰해야 합니다.
- 단순 비디오 프로젝트 전용입니다. 텍스트/이미지/별도 음성 트랙, LUT·마스크·효과·전환·링크·애니메이션이 있는 구성, 사용자 지정 출력 이름·경로·명령·필터는 받지 않습니다. MP4 입력도 고정 로컬 MOV 디먹서·H.264/AAC 디코더만 사용하며 포맷의 외부 트랙 참조를 명시적으로 끕니다. 일반 임의 미디어 샌드박스는 아닙니다.
- 데이터 루트 아래 세 디렉터리를 시작 시 핸들로 고정합니다. 등록부와 기술 정보가 일치하는 일반 원본 파일만 열어, 제한된 크기로 전용 임시 디렉터리에 복사합니다. 렌더러에 넘기기 전에 고정 로컬 FFprobe로 실제 코덱·해상도·프레임률·재생 시간·패킷 수를 확인합니다(자산당 최대 4초). 일반 편집기와 같은 그래프·렌더러는 이 복사본만 엽니다. 프로젝트·미디어 원본을 쓰지 않습니다. 결과는 운영자가 지정한 사적 디렉터리에 무작위 ID로 한 번에 공개하고 기존 파일은 덮어쓰지 않습니다. 파일 경로·이름·FFmpeg 원문 오류·미디어 바이트는 MCP 응답에 포함하지 않습니다.
- 시작 전과 결과 공개 직전에 저장 리비전을 확인합니다. 바뀌면 새 파일을 공개하지 않습니다. 마지막 확인 이후 다른 프로세스의 저장을 원자적으로 막는 방식은 아니며, 저장 리비전이 미디어 바이트까지 인증하지 않습니다. 승인된 저장본과 실행 시작 시 복사한 실제 자산을 렌더합니다. 파일시스템은 하드링크를 지원해야 하며, 강제 종료·전원 차단 때 숨김 임시 파일이 남을 수 있습니다. OS 수준 샌드박스나 범용 사용자 미디어용 기능으로 간주하지 마세요.

## 검증

```sh
.venv-mcp/bin/python -B qa/test_mcp_approved_render.py
```

이 테스트는 짧은 빨강·청록 화면과 합성음을 만들어 공식 MCP SDK로 15프레임(0.5초)을 실제 인코딩합니다. FFprobe로 H.264/AAC와 프레임 수를 확인하고 영상과 소리를 디코딩해 요청한 청록 구간과 일치하는지 확인합니다. 테스트는 링크·범위·낡은 리비전·중복 실행도 검사하며 실제 사용자 데이터나 호스트 설정은 사용하지 않습니다.

### Read the current approval state

The same opt-in host also exposes read-only `get_approved_range_render_status`. It requires the exact same project ID, start and exclusive end frames, MP4 preset and saved revision as the launch approval. It rechecks the private pinned directory handles and project revision. It never opens a source or output file, starts a process, or submits a render.

- `not_consumed`: this host has not spent the approval. This does **not** confirm that the media exists or is renderable.
- `consumed_without_receipt`: execution spent the approval but no output publication was confirmed. Pre-encode validation refusals do not spend it.
- `published`: this host has confirmed one publication and returns its opaque output ID and publication-time byte count. The receipt is in memory only. It does not verify that the file still exists or is unchanged, and contains no path or bytes.

The render remains synchronous. This is not a background job, live progress feed, cancellation tool, persistent history or file download. The default MCP host does not expose either approved-render tool.
