# 컷 스튜디오 로컬 MCP 읽기 v1

선택 설치 기능입니다. 기존 편집기 실행 파일, 기본 Python 설치, FFmpeg, 포트 설정은 변경하지 않습니다. Python 3.11 이상과 [공식 MCP Python SDK 2.4.0](https://pypi.org/project/mcp/2.4.0/)을 별도 가상환경에 설치합니다. 로컬 MCP 호스트가 이 프로세스를 **stdio**로 실행하도록 등록해야 하며, 이 기능은 리스닝 포트나 HTTP/SSE 서버를 열지 않습니다. AI 모델, 채팅 또는 원격 MCP 연결을 설정하지 않습니다.

```sh
cd /절대경로/unified-editor
python3 -m venv .venv-mcp
.venv-mcp/bin/python -m pip install -r requirements-mcp.txt
.venv-mcp/bin/python -B qa/test_mcp_readonly.py
```

실제 등록은 신뢰하는 로컬 호스트에만 하세요. 호스트별 설정 형식은 다르지만, 일반적인 **실행 명령/인수** 설정의 예시는 다음과 같습니다. `data`는 본인이 읽기를 허용할 이미 존재하는 폴더로 바꿉니다. 더 좁은 범위가 필요하면 승인한 저장 프로젝트 파일만 별도 데이터 폴더의 `projects/`에 복사하고, 그 데이터 폴더를 지정하세요. 터미널에서 프로세스를 직접 실행하면 도구 화면이 뜨는 것이 아니라 stdin/stdout 프로토콜 연결을 기다립니다.

```json
{
  "mcpServers": {
    "cut-studio-readonly": {
      "command": "/절대경로/unified-editor/.venv-mcp/bin/python",
      "args": ["-B", "/절대경로/unified-editor/cutstudio_mcp.py", "--data-root", "/절대경로/unified-editor/data"]
    }
  }
}
```

시작 시 설정된 루트의 `projects/` 아래에서 `[A-Za-z0-9_-]{1,64}.cutstudio.json` 이름의 일반 저장 파일만 읽습니다. 프로젝트 파일 symlink·hardlink, projects 디렉터리 symlink, 특수 파일, 경로 형태 ID, 2 MiB를 넘는 JSON은 허용하지 않습니다. 파일의 선언 ID가 파일명 ID와 일치해야 합니다. 자동 저장본, 미저장 브라우저 상태, 미디어, 프리셋, 원격 URL은 읽지 않습니다. stdout에는 [MCP stdio 메시지](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)만 쓰고 로그는 stderr로 보냅니다.

## 도구 계약

| 도구 | 입력 | 출력 |
|---|---|---|
| `list_projects` | `limit` (기본 10, 최대 25), `after_project_id` (다음 페이지에 사용) | 안정 프로젝트 ID, 리비전, 해상도·FPS, 전체 프레임 길이, 트랙·클립 종류별 개수, `nextAfterProjectId` 및 이번 페이지에서 건너뛴 무효 저장본 수 |
| `get_timeline` | `project_id`, `start_frame` (기본 0), `end_frame_exclusive` (기본 타임라인 끝), `limit` (기본 50, 최대 100), `offset` (기본 0), `expected_revision` (선택) | 조회 범위, 리비전, 트랙 ID·종류·잠금/뮤트, 클립 ID·트랙 ID·종류·시작/끝/길이·소스 시작 프레임, 범위 내 전체 클립 수와 `nextOffset` |
| `get_clip_details` | `project_id`, `clip_id`, `expected_revision` (필수) | 해당 클립의 기술 메타데이터와 트랙 잠금/뮤트, 같은 트랙에서 이전 클립 끝과 다음 클립 시작, 겹친 클립 수 |
| `preview_split` | `project_id`, `clip_id`, `at_frame`, `expected_revision` (필수) | 분할 전 클립의 범위와 가상의 왼쪽·오른쪽 조각의 시퀀스/소스 범위. 새 조각은 아직 ID가 없고 미디어 ID나 경로는 반환하지 않음. |

프로젝트 목록은 ID의 사전식 순서입니다. 디렉터리 탐색 최대 2,048개, 한 목록 호출의 파일 읽기 최대 64개입니다. 반환한 `nextAfterProjectId`가 `null`이 아니면 다음 호출에 사용합니다. 무효 저장본만 만난 페이지는 비어 있어도 다음 커서가 올 수 있습니다. 타임라인의 프레임은 정수이며 0부터 셉니다. 범위 및 클립은 `[시작, 끝)`입니다. 예를 들어 [10, 20)에 [5, 10) 클립은 포함되지 않습니다. 범위를 가로지른 클립에 대해 조회 범위로 잘라낸 복제본 대신 저장된 전체 컷의 위치를 반환합니다. 영상·음성의 소스 위치는 해당 프로젝트 FPS의 프레임 수이며, 자산을 열어 재검사한 값은 아닙니다.

ID는 저장본이 가진 안정 ID입니다. 제목, 트랙·파일 이름, 컷의 텍스트, 자막, 토큰, 미디어 파일 주소, 전체 프로젝트 본문을 응답하지 않습니다. 리비전은 원본 저장 스냅샷을 UTF-8의 키 정렬 JSON(`ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False`)으로 직렬화해 `sha256:<64자리 소문자 hex>`로 나타낸 비교 토큰입니다. 공백·키 순서만 바뀌면 동일하며 정수와 부동소수점 JSON 타입은 그대로입니다. 권한 토큰이 아닙니다. 페이지 전체를 이어 읽거나 새 상태를 검사할 때 같은 `expected_revision`을 전달하면 저장본이 바뀐 경우 `REVISION_MISMATCH`로 다시 조회해야 함을 알립니다. 요청 오류는 간결한 고정 코드로 반환하며 프로젝트 값이나 경로를 덤프하지 않습니다.

컷 미리보기는 기존 저장본의 일반 영상·오디오 클립만 지원합니다. 현재 리비전과 일치할 때만 검증하고, 잠금·링크·시간 의존 효과·전환처럼 보존할 수 없는 편집은 고정 오류로 거절합니다. 성공해도 **아무 파일도 바꾸지 않습니다**.

**기본 읽기 전용 모드의 범위:** 실제 편집 적용·쓰기·삭제·실행·렌더, 원격 연결 및 미디어 조회는 제공하지 않습니다. 지정된 분할 한 건을 새 프로젝트에 저장하는 별도 모드는 [운영자 승인 분할 복사 안내](local-mcp-approved-split-copy.md)를 보세요. 렌더를 시작하지 않는 [구간 내보내기 계획 모드](local-mcp-range-plan.md)도 별도 옵션입니다. [운영자 승인 합성 렌더 실험](local-mcp-approved-render.md)은 이 읽기 전용 서버와 별도로 실행합니다. stdio 서버 자체는 지정한 로컬 호스트에만 데이터를 주지만 호스트나 모델 제공사가 데이터를 어떻게 전달·보존하는지는 이 기능으로 제어할 수 없습니다. 따라서 민감 프로젝트는 별도의 승인 폴더를 지정하고 로컬 호스트 정책도 확인하세요.

클립 상세 조회는 저장 리비전이 일치할 때만 응답합니다. 이전 끝과 다음 시작은 대상과 겹치지 않는 같은 트랙의 가장 가까운 경계이며, 없으면 `null`입니다. 끝과 시작이 닿는 것은 겹침이 아닙니다. 이 조회는 미디어를 열거나 편집 가능성을 보장하지 않습니다.

## 검증

Mac mini의 임시 Python 3.13 가상환경에 공식 SDK 2.4.0을 설치하고, SDK의 `stdio_client` 및 `ClientSession`으로 실제 서브프로세스에 연결했습니다. `initialize`의 협상 버전은 `2025-11-25`이며 도구 검색에서 위 네 가지 읽기 전용 도구를 확인했습니다. 정상 컷의 예상 두 구간, 잠금 거절, 오래된 컷 요청 거절까지 실제 SDK에서 확인했습니다. 합성 파일에서 페이징·프레임 경계·읽기 반복·정규 리비전 및 잘못된 범위를 검사했습니다. 경로 우회, 절대 경로, symlink·hardlink·FIFO, 복구 사본, 손상·과대 JSON, 오래된 리비전, 없는 렌더 도구를 거절하고 제목·미디어 경로·합성 토큰이 응답에 없는 것을 확인했습니다. 기존 저장본은 그대로 유지됐습니다. 사용자 미디어나 실제 저장본으로 테스트하지 않았습니다.
