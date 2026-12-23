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
| `get_timeline_guides` | `project_id`, `expected_revision` (필수) | 정렬된 마커 프레임과 저장된 내보내기 In/Out 및 상태. 마커 이름·ID는 제외. |
| `get_track_states` | `project_id`, `expected_revision` (필수) | 저장 트랙 순서, 잠금·뮤트·동기 리플 설정, 캡션 구분, 오디오 솔로·게인과 실효 표시·믹스 허용 상태. 이름 없이 조회. |
| `get_clip_details` | `project_id`, `clip_id`, `expected_revision` (필수) | 해당 클립의 기술 메타데이터와 트랙 잠금/뮤트, 같은 트랙에서 이전 클립 끝과 다음 클립 시작, 겹친 클립 수 |
| `preview_split` | `project_id`, `clip_id`, `at_frame`, `expected_revision` (필수) | 분할 전 클립의 범위와 가상의 왼쪽·오른쪽 조각의 시퀀스/소스 범위. 새 조각은 아직 ID가 없고 미디어 ID나 경로는 반환하지 않음. |
| `preview_split_batch` | `project_id`, `splits` (1–8개의 서로 다른 `{"clip_id": "...", "at_frame": 정수}`), `expected_revision` (필수) | 요청 순서대로 분할 전후의 시퀀스/소스 범위와 현재·예상 클립 수. 모두 검증할 때만 계획을 반환. |

프로젝트 목록은 ID의 사전식 순서입니다. 디렉터리 탐색 최대 2,048개, 한 목록 호출의 파일 읽기 최대 64개입니다. 반환한 `nextAfterProjectId`가 `null`이 아니면 다음 호출에 사용합니다. 무효 저장본만 만난 페이지는 비어 있어도 다음 커서가 올 수 있습니다. 타임라인의 프레임은 정수이며 0부터 셉니다. 범위 및 클립은 `[시작, 끝)`입니다. 예를 들어 [10, 20)에 [5, 10) 클립은 포함되지 않습니다. 범위를 가로지른 클립에 대해 조회 범위로 잘라낸 복제본 대신 저장된 전체 컷의 위치를 반환합니다. 영상·음성의 소스 위치는 해당 프로젝트 FPS의 프레임 수이며, 자산을 열어 재검사한 값은 아닙니다.

ID는 저장본이 가진 안정 ID입니다. 제목, 트랙·파일 이름, 컷의 텍스트, 자막, 토큰, 미디어 파일 주소, 전체 프로젝트 본문을 응답하지 않습니다. 리비전은 원본 저장 스냅샷을 UTF-8의 키 정렬 JSON(`ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False`)으로 직렬화해 `sha256:<64자리 소문자 hex>`로 나타낸 비교 토큰입니다. 공백·키 순서만 바뀌면 동일하며 정수와 부동소수점 JSON 타입은 그대로입니다. 권한 토큰이 아닙니다. 페이지 전체를 이어 읽거나 새 상태를 검사할 때 같은 `expected_revision`을 전달하면 저장본이 바뀐 경우 `REVISION_MISMATCH`로 다시 조회해야 함을 알립니다. 요청 오류는 간결한 고정 코드로 반환하며 프로젝트 값이나 경로를 덤프하지 않습니다.

컷 미리보기는 기존 저장본의 일반 영상·오디오 클립만 지원합니다. 현재 리비전과 일치할 때만 검증하고, 잠금·링크·시간 의존 효과·전환처럼 보존할 수 없는 편집은 고정 오류로 거절합니다. 성공해도 **아무 파일도 바꾸지 않습니다**.

**기본 읽기 전용 모드의 범위:** 실제 편집 적용·쓰기·삭제·실행·렌더, 원격 연결 및 미디어 조회는 제공하지 않습니다. 지정된 분할 한 건을 새 프로젝트에 저장하는 별도 모드는 [운영자 승인 분할 복사 안내](local-mcp-approved-split-copy.md)를 보세요. 렌더를 시작하지 않는 [구간 내보내기 계획 모드](local-mcp-range-plan.md)도 별도 옵션입니다. [운영자 승인 합성 렌더 실험](local-mcp-approved-render.md)은 이 읽기 전용 서버와 별도로 실행합니다. stdio 서버 자체는 지정한 로컬 호스트에만 데이터를 주지만 호스트나 모델 제공사가 데이터를 어떻게 전달·보존하는지는 이 기능으로 제어할 수 없습니다. 따라서 민감 프로젝트는 별도의 승인 폴더를 지정하고 로컬 호스트 정책도 확인하세요.

클립 상세 조회는 저장 리비전이 일치할 때만 응답합니다. 이전 끝과 다음 시작은 대상과 겹치지 않는 같은 트랙의 가장 가까운 경계이며, 없으면 `null`입니다. 끝과 시작이 닿는 것은 겹침이 아닙니다. 이 조회는 미디어를 열거나 편집 가능성을 보장하지 않습니다.

여러 클립의 분할 계획은 같은 저장 리비전에서 한 번에 검증합니다. 원본 클립당 분할은 하나만 허용하고 이전 단계의 가상 조각을 후속 단계에서 참조할 수 없습니다. 하나라도 실패하면 부분 계획 없이 `SPLIT_BATCH_ITEM_REJECTED:<1부터 세는 단계>:<코드>`로 응답합니다. 합산 결과가 180개 클립을 초과하면 `SPLIT_BATCH_CLIP_LIMIT`로 거절합니다. 지정한 리비전이 달라지면 다시 읽어야 합니다. 요청 필드와 형식 오류는 값을 내보내지 않는 `INVALID_SPLIT_BATCH_ARGUMENTS`입니다. 이 도구는 승인 토큰이나 렌더 요청이 아니며 미디어를 열거나 적용하지 않습니다.

`get_timeline_guides`는 저장한 마커의 위치만 오름차순으로 알려줍니다. 같은 프레임의 여러 마커는 위치가 반복되며, 타임라인 끝 뒤에 저장된 마커도 반환합니다. 범위는 `unset` (둘 다 없음), `incomplete` (한쪽 없음), `invalid` (역순·길이 0·타임라인 끝 초과), `ready` (타임라인 범위 내)로 구분합니다. `ready`는 저장한 In/Out의 기하 조건만 만족한다는 뜻이며, 렌더 가능 여부나 미디어 존재를 보장하지 않습니다. 마커 배열은 최대 100개이고, 프레임에 정렬되지 않은 위치나 손상된 가이드 구조는 `INVALID_PROJECT`로 거절합니다. 마커 원문, 파일 경로, 미저장 UI 선택을 제공하지 않습니다.

## 검증

Mac mini의 임시 Python 3.13 가상환경에 공식 SDK 2.4.0을 설치하고, SDK의 `stdio_client` 및 `ClientSession`으로 실제 서브프로세스에 연결했습니다. `initialize`의 협상 버전은 `2025-11-25`이며 도구 검색에서 기본 읽기 전용 도구를 확인했습니다. 정상 컷의 예상 두 구간, 잠금 거절, 오래된 컷 요청 거절까지 실제 SDK에서 확인했습니다. 합성 파일에서 페이징·프레임 경계·읽기 반복·정규 리비전 및 잘못된 범위를 검사했습니다. 경로 우회, 절대 경로, symlink·hardlink·FIFO, 복구 사본, 손상·과대 JSON, 오래된 리비전, 없는 렌더 도구를 거절하고 제목·미디어 경로·합성 토큰이 응답에 없는 것을 확인했습니다. 기존 저장본은 그대로 유지됐습니다. 사용자 미디어나 실제 저장본으로 테스트하지 않았습니다.

배치 분할은 모델 없이 공식 SDK로 24·30·60 FPS 합성 저장본을 확인했습니다. 두 컷의 정확한 시퀀스·소스 프레임과 순서를 확인하고, 두 번째 요청이 잠김·범위 밖·미지원이면 전체 계획을 거절합니다. 중복·클립 제한·오래된 리비전·예상하지 않은 필드도 검사했으며 원본 바이트와 데이터 폴더가 그대로였습니다.

### 선택 모드: 원본 미디어 준비 상태

`--data-root`로 지정한 루트에 `media/`가 있고 운영자가 `--enable-source-status`를 명시한 경우에만 `get_timeline_source_status`가 추가됩니다. 다른 승인 실행 옵션과 동시에 사용할 수 없습니다. 도구는 `project_id`, `expected_revision`만 받고 고정된 저장 리비전에서 타임라인이 참조하는 고유 원본과 미디어 클립의 총수·준비 수·미준비 수를 반환합니다. 자산 ID·이름·파일 경로·미디어 내용은 반환하지 않습니다. 문자 클립과 미사용 원본은 제외하며 32개를 넘는 고유 원본은 거절합니다.

미디어 파일은 열지 않고, 해당 원본의 제한된 로컬 JSON 메타데이터와 일반 파일 존재만 점검합니다. 프록시는 대신 인정하지 않습니다. 원본 누락·심볼릭 링크·하드 링크·비정상 메타데이터는 거절하거나 미준비로 집계합니다. 저장 리비전은 타임라인에 대한 것이고 파일 준비 상태는 조회 시점 값입니다. 준비 수는 디코딩 성공, 소재 내용의 일치 또는 렌더 가능을 보장하지 않습니다.

### 트림 사전검증

`preview_trim`은 저장 리비전과 프로젝트·클립 ID, 정수 시퀀스 프레임 `start_frame`, `end_frame_exclusive`를 받습니다. 현재 길이보다 짧고 비어 있지 않은 내부 범위만 예측합니다. 두 경계는 원래 클립의 끝점에 닿아도 되며, 한 프레임만 남기는 것도 가능합니다. 반환하는 시작·끝은 각각 반개구간의 시퀀스·소스 프레임입니다. 소스 범위는 기존 In에서 앞부분이 줄어든 프레임만큼 이동합니다. 같은 클립 ID가 유지되고, 다른 클립은 움직이지 않습니다. 실제 실행·원본 확장·리플 트림·쓰기·미디어 열기를 하지 않습니다. 링크·잠금·리타임·전환·페이드·시간 의존 효과 등 보존 가능성을 확인하지 못한 경우 고정 코드로 거절합니다.

공식 MCP SDK stdio에서 24·30·60 FPS, 양쪽·한쪽 경계와 한 프레임 결과, 리비전·경계·잠금 거절 및 파일 바이트 불변을 검증했습니다.

### 트랙 표시와 오디오 믹스 상태

`get_track_states`에서 `visualLayerEnabled`는 뮤트되지 않은 영상 트랙인지, `audioMixEnabled`는 트랙 차원에서 오디오 믹스를 허용하는지를 나타냅니다. 뮤트된 솔로는 다른 트랙을 막지 않으며, 활성 오디오 솔로가 영상 표시를 끄지는 않습니다. 캡션에는 믹서 제어가 없고 기존 저장 정규화처럼 오디오 솔로·게인을 반영하지 않습니다. 이 값은 미디어 존재, 재생 위치, 클립 음량, 실제 신호·라우드니스를 나타내지 않습니다. 파일·미디어를 열거나 편집하지 않습니다(기존 승인된 저장 JSON만 읽습니다).

### 클립 제거 사전검증

`preview_delete_clip`은 프로젝트 ID, 클립 ID, 저장 리비전을 받고 잠기지 않은 일반 영상·오디오 클립 하나를 다른 클립 이동 없이 가상 제거합니다. 기존 클립의 시퀀스 및 소스 프레임 범위, 가상 결과의 전체 클립 수와 끝 프레임, 제거 구간에 여전히 겹치는 같은 트랙 클립 수를 반환합니다. 겹치는 레이어가 남을 수 있으므로 그 구간의 빈 화면을 보장하지 않습니다. 링크·리타임·키프레임·전환 등 안전한 보존을 확인하지 못하면 거절합니다. 이 조회는 승인값을 만들지 않고 실제 클립 또는 원본 파일을 삭제하지 않습니다.

### 같은 트랙 내 이동 사전검증

`preview_move_clip`은 프로젝트 ID, 클립 ID, 저장 리비전과 정수 시퀀스 프레임 `target_start_frame`을 받습니다. 잠기지 않은 일반 영상·오디오 클립 한 개를 기존 트랙의 빈 시퀀스 구간으로 옮기는 결과를 예측합니다. 기존 소스 범위와 클립 길이는 그대로이며, 클립의 앞뒤 범위와 예상 타임라인 끝을 반환합니다. 같은 트랙의 다른 클립과 겹치면 거절하고, 끝과 시작이 닿거나 다른 트랙과 겹치는 것은 허용합니다. 링크·리타임·키프레임·전환 등 공유 편집 안전 조건을 적용합니다. 다른 트랙, 덮어쓰기, 리플, 해당 위치 그대로의 요청은 지원하지 않습니다. 파일·클립 변경은 하지 않습니다.

### 여러 컷 트림 사전검증

`preview_trim_batch`는 저장 리비전과 클립별 `clip_id`, `start_frame`, `end_frame_exclusive`를 1~8개 받습니다. 각 컷은 서로 달라야 하며 단일 `preview_trim`의 반개구간·소스 경계·트랙 잠금·효과·링크 조건을 그대로 적용합니다. 모두 통과할 때 요청 순서대로 계획과 예상 타임라인 길이를 반환합니다. 한 컷이라도 실패하면 `TRIM_BATCH_ITEM_REJECTED:<1부터 세는 단계>:<코드>` 오류만 반환하며 일부 결과를 성공으로 표시하지 않습니다. 클립의 수는 바뀌지 않고 다른 컷이 연쇄 이동하지 않습니다. 실제 적용·미디어 접근·쓰기·승인 발급을 하지 않습니다.

### 같은 트랙 내 복제 사전검증

`preview_duplicate_clip`은 프로젝트 ID, 클립 ID, 저장 리비전과 정수 시퀀스 프레임 `target_start_frame`을 받습니다. 잠기지 않은 단순 영상·오디오 클립 한 개를 기존 트랙의 빈 구간에 복제하는 결과를 예측합니다. 원래 클립과도 겹치지 않아야 하며 맞닿는 경계나 다른 트랙과의 겹침은 허용합니다. 길이와 소스 범위는 유지되고 가상 새 ID는 `null`입니다. 클립 상한 180개, 링크·리타임·전환·시간 의존 효과 등에 대한 기존 안전 조건을 적용합니다. 예상 클립 수와 타임라인 끝을 반환하지만 실제 ID 할당, 리플, 저장, 원본 복제 또는 미디어 접근은 하지 않습니다.

### 여러 복제 배치 사전검증

`preview_duplicate_clip_batch`는 저장 리비전과 `clip_id`·`target_start_frame`의 복사 후보 1~8개를 받습니다. 단일 복제의 안전 조건을 적용한 뒤 후보끼리도 같은 트랙에서 겹치지 않는지 확인합니다. 같은 원본을 서로 다른 비충돌 위치에 여러 번 참조할 수 있습니다. 모두 통과할 때만 입력 순서대로 가상 결과와 전체 예상 클립 수·길이를 반환합니다. 클립 상한은 전체 180개이며, 실패 시 부분 계획 없이 고정 코드와 단계만 제공합니다. 실제 편집, 원본 복사, ID 생성, 중첩 또는 덮어쓰기는 실행하지 않습니다.

### 트랙 빈 구간 조회

`get_track_gaps`는 프로젝트 ID, 트랙 ID, 정확한 저장 리비전과 정수 `start_frame`, `end_frame_exclusive`, `min_gap_frames`를 받습니다. 편집기 타임라인 상한 안에서 조회할 수 있고, 기존 타임라인 끝 뒤에서도 조회할 수 있습니다. 저장 컷이 차지하는 구간의 합집합을 제외한 반개구간 중 최소 길이를 만족하는 최대 20개를 시간순으로 반환하며 전체 일치 구간 수와 잘림 여부도 표시합니다. 음소거·잠금 상태여도 해당 트랙에 놓인 컷은 점유에 포함됩니다. 다른 트랙은 고려하지 않습니다. 이름, 경로, 파일, 소재를 제공하지 않으며 이용 가능한 자리나 편집 승인을 보장하지 않습니다.

### 트림·제거 혼합 사전검증

`preview_reduce_edit_batch`는 정확한 저장 리비전에 대해 서로 다른 클립을 대상으로 하는 1~8개 단계의 트림(`op: trim`)과 클립 제거(`op: delete`)를 한 번에 점검합니다. 트림은 원래 구간보다 짧은 반개구간만 남기고, 제거는 한 클립의 배치만 없애는 계획입니다. 둘 모두 위치를 확장하거나 다른 클립을 이동하지 않습니다. 단계는 같은 저장본에서 독립 검증하며 같은 클립을 두 번 지정하는 요청, 후속 단계가 앞 단계 결과에 의존하는 작업, 잠금·링크·전환 등을 보존할 수 없는 작업은 허용하지 않습니다. 실패 시 단계 번호와 고정 오류만 반환합니다. 성공 시 원래 순서의 계획, 예상 클립 수와 타임라인 끝을 반환하지만 파일이나 편집 데이터에 적용하지 않습니다.

### 자막 내보내기 경고 요약

`get_caption_export_diagnostics`는 프로젝트 ID, 저장 리비전, 정수 프레임 반개구간으로 저장된 자막 트랙을 점검합니다. 일반 제목은 제외합니다. 범위에 걸친 자막 수, 비어 있지 않은 자막 수, 음소거 트랙의 자막 수, 범위 경계에 걸친 자막 수, 서로 겹치는 자막 쌍 수와 고정 경고를 반환합니다. 현재 일반 SRT는 뮤트된 트랙도 포함하고 빈 자막을 제외하므로 이 차이를 표시합니다. 지정 범위는 진단 범위일 뿐 실제 SRT는 전체 자막을 내보내며, 영상 번인 가시성이나 스타일·인코딩 성공은 판정하지 않습니다. 자막 원문·트랙 이름·경로·자산을 반환하지 않으며 미디어 접근이나 파일 생성을 하지 않습니다.

### 분할 사본 승인 경계 사전검증

`--enable-split-copy-approval-preview` 별도 로컬 모드에서만 `preview_split_copy_approval`을 노출합니다. 실제 분할 사본 승인·렌더와 동시에 켤 수 없습니다. 운영자 소유의 비공개 프로젝트 폴더와 정확한 저장 리비전, 분할 경계, 가상 사본의 구조·저장 크기 제한을 실제 승인 실행 경로와 같은 검사로 점검합니다. 생성 ID를 요청하거나 반환하지 않습니다. 성공해도 `operatorApprovalRequired: true`, `approvalGranted: false`, `destination: new_project_only`, `overwriteAllowed: false`, `sourceMutationAllowed: false`, `createdProject: false`입니다. 이 예측은 승인·토큰·새 프로젝트가 아니며, 쓰기 권한이나 미래 파일 충돌을 확인 또는 보장하지 않습니다. 이 모드에는 적용 도구가 없고 호출은 저장 JSON만 읽습니다.

### 내보내기 형식의 저장 정보 진단

`--enable-range-compatibility`를 명시한 로컬 모드에서만 `inspect_range_export_compatibility`가 추가됩니다. 정확한 프로젝트 리비전과 반개구간 프레임 범위로 H.264 MP4와 ProRes 422 MOV의 저장 타임라인 조건을 검사합니다. 구간 내 잠재 기여가 없는 경우, 저장 자산 참조 누락, 소스 프레임 범위 오류, 이 검증기가 처리하지 못하는 효과나 전환 배치 등에 고정 상태·이유를 표시합니다. HEVC와 ProRes 4444 알파는 이 검증 범위 밖이므로 `not_checked`입니다. `metadata_match`는 지원되는 순수 검사에 맞았다는 뜻으로 파일·코덱 가용성, 전체 효과 지원, 성공적인 디코딩이나 내보내기를 뜻하지 않습니다. 실제 미디어 폴더와 인코더를 열지 않고 작업이나 파일을 만들지 않으며, 미디어 경로나 외부 링크를 반환하지 않습니다. 실제 원본 파일 메타데이터 검사가 필요한 기존 별도 구간 계획과 다르며, 기존 승인·실행 도구에 결합되지 않습니다.

### 선택 모드: 저장된 원본 프레임 주소 (AI-B03 기반)

`--enable-frame-addresses`를 별도로 켜면 `get_frame_source_addresses`가
추가됩니다. 기본 도구 구성은 바뀌지 않고, 다른 승인·진단 모드와 동시에
사용할 수 없습니다. 영상을 읽지 않으며, `media/` 폴더가 없어도 됩니다.

입력은 `project_id`, `track_id` (한 개의 영상 트랙), `frames` (서로 다른
정수 시퀀스 프레임 1~16개), `expected_revision`입니다. 프레임은 0부터
세고 전체 타임라인의 끝은 제외합니다. 결과는 입력 순서를 유지합니다.
지정된 트랙에서 [시작, 끝) 조건에 맞춘 결과이며, 다른 트랙이나 합성
화면에 무엇이 보이는지를 판단하지 않습니다.

- `source_frame`: 해당 위치에 일반 1× 영상 클립 하나가 있고, 저장된
  원본 프로파일의 FPS가 프로젝트와 일치하고 프레임 수가 유효할 때만
  `clipId` 및 0부터 센 `sourceFrame`을 반환합니다.
- `gap`, `overlap`, `muted`, `not_video`: 지정 트랙의 공백, 복수 컷,
  음소거 또는 비영상 클립입니다.
- `unsupported_clip`: 시간 변형·전환·마스크 등 이 경로에서 승인하지
  않은 클립입니다.
- `source_metadata_unavailable`, `source_metadata_out_of_range`: 저장
  원본 메타데이터가 없거나 일치하지 않는 FPS, 원본 범위 초과입니다.

이는 저장된 메타데이터에 기반한 주소이고, 실제 원본 디코딩과 샘플 일치,
프록시, 썸네일·프레임 이미지, 원본 시작 타임코드, 렌더를 증명하지 않습니다.
미디어·경로·자산 ID·이름·텍스트를 돌려주지 않습니다. 승인된 저장 JSON
이외에는 아무 파일도 열거나 변경하지 않습니다. 공식 SDK 2.4.0 stdio
테스트에서 24·30·60 FPS, 순서 및 컷 경계, 공백·겹침·리타임·뮤트, 리비전,
한도, 민감 필드 비공개 및 원본 불변을 확인했습니다.

### 선택 모드: 운영자가 승인한 합성 원본 썸네일 (AI-B03)

기본 모드와 주소 메타데이터 모드에 이미지는 추가되지 않습니다. 다음은
별도로 만든 **로컬 합성 검증 폴더**에서만 실행하는 실험입니다. 실제
사용자 프로젝트나 비공개 촬영 영상에 대한 권한 부여 수단이 아닙니다.
운영자가 파일의 출처와 합성 여부를 확인해야 하며 도구는 합성 여부를
자동 판별하지 않습니다. 로컬 MCP 클라이언트가 반환된 이미지를 다른
서비스로 재전송할 수 있으므로 외부 모델을 이 검증에 연결하지 마세요.

```text
--approve-source-thumbnail PROJECT_ID TRACK_ID TIMELINE_FRAME ASSET_ID SOURCE_FRAME REVISION SOURCE_SHA256
```

다른 승인 모드와 함께 설정할 수 없습니다. 운영자 인수의 저장 리비전,
영상 트랙과 타임라인 프레임, 등록된 원본 ID, 0부터 센 원본 프레임 번호,
원본 파일의 SHA-256이 모두 조건에 맞아야 합니다. 도구 호출에는 프로젝트
ID, 트랙 ID, 타임라인 프레임, 저장 리비전만 전달합니다. SHA-256은 승인한
바이트를 고정하기 위한 비교값이며 클라이언트 응답에 포함하지 않습니다.
정확한 승인 요청의 원본 검사가 시작되면 같은 서버에서 재시도할 수
없습니다. 오류 또는 재시도가 필요하면 운영자가 별도로 다시 승인합니다.

범위는 private 0700 `projects/`, `media/`, 저장된 30fps 영상 트랙과
단일 영상 클립, 1 MiB/60프레임 이하의 무음 H.264 MP4로 한정합니다.
원본은 160×90 또는 320×180, YUV420P이며, 정확히 30fps·PTS 0부터 시작하는 프레임을
독립적으로 검사합니다. 미디어 이름은 승인한 등록 ID 뒤에 `.mp4`를
붙여 정해지고, 임의 경로·링크·외부 데이터 참조·네트워크 프로토콜을
사용하지 않습니다. 프로젝트·미디어 파일은 수정하지 않고, 복사한 임시
승인 원본은 검사와 디코딩 뒤 제거합니다.

응답은 고정 기술 메타데이터와 160×90 PNG 한 장을 MCP 이미지 블록으로
제공합니다. 영상의 합성 결과나 효과 적용 화면이 아니며, 추정·보간한
픽셀이 아닌 승인한 원본의 한 프레임을 디코딩한 결과입니다. 소스 경로,
자산 ID, 오디오, 파일 다운로드 URL, 렌더 작업은 반환하지 않습니다.

`PYTHONPATH=.:qa .venv-mcp/bin/python -B -m unittest qa.test_mcp_approved_thumbnail`
공식 MCP SDK 2.4.0 stdio 검증에서 합성된 빨강·초록·파랑 프레임 중
타임라인 5에 해당하는 원본 4번만 실제 PNG로 읽었습니다. 다른 범위,
오래된 리비전, 과외 경로 인수, 해시 불일치, 링크 원본, 승인 재사용을
차단했고 성공·실패 모두 저장본과 미디어 바이트 불변을 확인했습니다.
일반 프로젝트, 실제 전화 촬영물, 해당 소스 외 접근, 썸네일 브라우징,
프록시와 외부 모델 연동은 지원하지 않습니다.

### Operator-approved trim to a separate native project

`preview_trim` remains read-only. Use it first to inspect the exact retained timeline and source bounds. From a separate host process, a local operator can approve that exact tuple:

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-trim-copy SOURCE_ID CLIP_ID START END_EXCLUSIVE sha256:REVIEWED_REVISION
```

The selected directory contains an owner-only `projects/` directory, normally mode `0700`. This startup mode is mutually exclusive with all other opt-ins and adds only `apply_approved_trim_copy`, which accepts the same fields as `preview_trim`. It permits one published native project copy, with a host-generated UUID, in the pinned directory. It cannot accept a destination, overwrite an existing entry, alter the original project, open a media asset, execute a command or reach any network service. Relaunch without the approval flag to remove the tool. An approval is bound to the running process, not a token usable by a client; do not add it permanently to an agent's configuration.

The in-memory edit uses the same non-ripple single-clip trim planner: a strictly shorter, nonempty frame interval on a supported audio/video clip. The planner still rejects unsupported linked, retimed, locked, transitioned and animated cases. The source revision is checked before planning and again when publishing the staged result; an occupied destination leaves both the source and the occupying entry unchanged. Response fields are project IDs, revisions and the same technical timeline rows available from preview. Asset references are retained as native project data; no media is copied or disclosed to the MCP client. This is not a general agent write interface, multi-edit transaction or undo workflow.

### Operator-approved same-track move to a separate native project

Review `preview_move_clip` first. The local operator then launches a separate host with the reviewed tuple, including the existing track ID shown in the preview:

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-move-copy SOURCE_ID CLIP_ID TRACK_ID TARGET_START sha256:REVIEWED_REVISION
```

The exclusive opt-in adds `apply_approved_move_copy(project_id, clip_id, track_id, target_start_frame, expected_revision)`. It allows one successful publication of a new native project under a host-generated UUID in the pinned owner-only projects directory. Like the preview, it accepts only a supported media clip on the same track, an actual change in timeline position, and an empty target interval. The approved existing track ID must match the planner. It never reassigns a track, shifts another clip, changes the original range or source file, opens media, or accepts an output destination. Invalid requests do not consume the approval. The same saved-revision checks and atomic non-overwriting publisher as trim-copy apply. The result contains only redacted timeline rows and IDs/revisions. This is not a generic write API, ripple move, or cross-track move.

### Operator-approved clip omission from a separate native project

Review `preview_delete_clip` first. If the intended clip and timeline range match, the local operator can authorize omitting that one clip **from a new copy only**:

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-delete-copy SOURCE_ID CLIP_ID TRACK_ID sha256:REVIEWED_REVISION
```

The separate opt-in adds `apply_approved_delete_copy(project_id, clip_id, track_id, expected_revision)`. It reuses the deletion preview's support checks and the exact track must match. This is non-ripple: the other clips, assets, tracks and markers keep their values. It cannot remove a source asset, modify the original project, execute a process, operate on multiple clips, or accept a file path. One publication succeeds per approval in the owner-only pinned project directory. UUID destinations cannot overwrite existing entries. The response contains redacted preview rows and project IDs/revisions, not a copy of the project contents. The default mode stays read-only.

### Operator-approved clip duplication into a separate native project

Review `preview_duplicate_clip` before launching a separate, exclusive local host:

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-duplicate-copy SOURCE_ID CLIP_ID TRACK_ID TARGET_START sha256:REVIEWED_REVISION
```

The opt-in adds `apply_approved_duplicate_copy(project_id, clip_id, track_id, target_start_frame, expected_revision)`. It accepts that exact saved-revision tuple only. The shared duplicate planner allows one supported ordinary media clip at a free interval on its same track; overlap with any existing clip (including the source clip), unsupported effects/timing, linked clips and the saved project limits still block it. No original clip moves. Both the new project and duplicate clip receive distinct host-generated UUIDs. The duplicate keeps its source bounds and uses the existing asset reference rather than making a media copy. Only the pinned owner-only projects directory is used; no arbitrary destination, network, decode or media read is available. The response is the redacted preview geometry with the duplicate clip ID filled in. An approval allows a single successful non-overwriting publication. Default remains read-only.

### Machine-readable local MCP coverage

Launch the exclusive `--enable-capability-report` mode and call `get_local_mcp_capabilities` with an empty argument object. It lists the default read-only tools, each mutually exclusive opt-in flag and its additional tools, whether its operations require an operator's exact startup approval or can open media, and explicitly bounded or unavailable editor areas. It carries no project IDs/revisions, assets, paths or approvals and reads no project files. It does not activate any reported mode or replace `tools/list` for discovering the current session's callable tools.

The limited native copies, source-thumbnail and render proofs are not full MCP coverage. In-place edits and undo, general marker editing, arbitrary effect actions and interchange, background rendering progress/cancellation, remote transport and external AI/VLM integration are still unavailable. The SDK regression enumerates every listed mode in an empty private fixture without running or approving an actual edit or render.

### Plain marker placement preview and approved copy

`--enable-marker-placement-preview` exposes `preview_marker_placement(project_id, frame, marker_kind, expected_revision)`. The only marker kind is `plain`, the native saved project marker (`id`, `name`, `time`), not export In/Out, a chapter or a clip marker. The frame must be an integer within the saved FPS's 0–1800 second project bounds. Existing same-frame markers do not block adding a marker; the report includes the count, not IDs or labels. The 100-marker cap is shared with browser authoring. The preview does not write anything.

To permit one exact marker without modifying an original, run a separate operator-approved host:

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-marker-copy SOURCE_ID FRAME plain sha256:REVIEWED_REVISION
```

This enables the preview and `apply_approved_marker_copy` with the same argument fields. The copy stores a fixed native label (`마커`), never caller text. It preserves all authored marker labels and other data inside the copy without echoing them to MCP clients, publishes under a new UUID without overwriting, uses owner-only pinned storage, and never opens media. This placement mode does not move or remove existing markers, accept arbitrary text input, or change the source. Default MCP behavior remains unchanged.

### Move an existing timeline marker in a separate copy

`--enable-marker-move-preview` exposes `preview_marker_move(project_id, marker_id, target_frame, expected_revision)`. It returns the original and target integer frames, marker ID and capacity/count metadata from the exact saved revision. It does not return any marker label. An existing marker can move when the project is at the 100-marker limit, including to a frame with other markers; a no-op is rejected by the MCP planner and ignored by the browser.

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-marker-move-copy SOURCE_ID MARKER_ID TARGET_FRAME sha256:REVIEWED_REVISION
```

The exclusive opt-in adds the read-only preview and `apply_approved_marker_move_copy` with the same arguments. The approved tuple must match exactly. The sole edit in the detached native snapshot is that existing marker's time; all labels and IDs stay unchanged. One successful non-overwriting UUID publication under the pinned private project directory spends the approval. There is no source write, asset read, arbitrary label, marker deletion, or rename.

### Omit one existing marker from a separate project copy

`--enable-marker-omission-preview` exposes `preview_marker_omission(project_id, marker_id, expected_revision)`. The result identifies the exact saved marker ID and its integer frame, plus how many other markers will remain at that frame. It does not disclose labels or alter the saved file.

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-marker-omit-copy SOURCE_ID MARKER_ID FRAME sha256:REVIEWED_REVISION
```

This exclusive mode enables the preview and `apply_approved_marker_omit_copy(project_id, marker_id, frame, expected_revision)`. The operator's frame must match the exact saved marker as well as the ID and revision. The new UUID project omits only that ID, including when other authored markers share its frame. Other markers and their labels remain untouched. No originals or files are deleted or overwritten and no media is opened. There is no general marker batch or rename support.

### Source-only clip slip in a new project copy

`--enable-slip-preview` exposes `preview_slip_clip(project_id, clip_id, delta_frames, expected_revision)` for one ordinary audio or video clip in a saved revision. The signed nonzero frame delta moves the source In and exclusive Out by the same amount. The clip's timeline start, duration, track and media identity stay unchanged. The saved source must contain the complete resulting window. Locked and caption tracks, same-track overlap, AV links, retiming, transitions, fades, time-dependent settings and enabled audio effects are fail-closed. This bounded native subset uses the same frame geometry as browser CUT-15 Slip, not browser Roll or Slide.

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-slip-copy SOURCE_ID CLIP_ID TRACK_ID SIGNED_DELTA sha256:REVIEWED_REVISION
```

This separate opt-in enables read-only slip preview and `apply_approved_slip_copy(project_id, clip_id, track_id, delta_frames, expected_revision)`. The signed offset, clip, track, project and saved revision must match the operator's exact tuple. The copy only changes the selected clip's `sourceIn` and the project identity; all assets and peer clips stay unchanged. The owner-only pinned store publishes at most one never-overwriting UUID copy. The original file and media are not opened for writing, and the operation never reads media, decodes frames, runs programs or communicates externally. MCP returns redacted before/after frame rows only.

### Roll a shared boundary between two adjacent clips in a new copy

`--enable-roll-preview` exposes `preview_roll_cut(project_id, left_clip_id, right_clip_id, track_id, delta_frames, expected_revision)`. Both clips must be ordinary unlinked audio or video on the same unlocked track, ordered left then right, and exactly adjacent on the saved frame grid. The signed nonzero delta moves their common cut but not their combined span. It keeps the left source In and right source Out fixed, and rejects a gap, an overlapping third clip, missing source handles, retime, links, transitions, or time-dependent effects. This is a strict subset of the browser's CUT-15 Roll In / Roll Out geometry.

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-roll-copy SOURCE_ID LEFT_CLIP_ID RIGHT_CLIP_ID TRACK_ID SIGNED_DELTA sha256:REVIEWED_REVISION
```

The exclusive approved host also exposes `apply_approved_roll_copy` with the same fields. Both boundaries are applied in one native snapshot and published together to an owner-only pinned new project UUID. The left duration and right start/duration/source In change together. All peers, assets, tracks, markers and originals are preserved; there are no in-place changes, partial writes, file paths, downloads, or media execution. Responses contain the two redacted geometry rows and saved revisions only. This is not a general multi-edit transaction or slide operation.

### Slide the middle of three adjacent clips in a new project copy

`--enable-slide-preview` exposes `preview_slide_clip(project_id, left_clip_id, center_clip_id, right_clip_id, track_id, delta_frames, expected_revision)`. The three distinct ordered clips must all be ordinary time-based media of the same kind on one unlocked track, directly adjacent with no other clip overlapping their combined span. The signed frame delta moves the center clip while retaining its duration and source In/Out, stretches the left end, and adjusts the right start and source In. The left start, right end and corresponding outer source limits stay fixed. Insufficient source handles, a zero or oversized move, gaps, linked media, retiming, transitions and time-dependent effects are refused.

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-slide-copy SOURCE_ID LEFT_CLIP_ID CENTER_CLIP_ID RIGHT_CLIP_ID TRACK_ID SIGNED_DELTA sha256:REVIEWED_REVISION
```

This exclusive approved mode adds `apply_approved_slide_copy` with identical arguments. Its one approved ordered tuple is checked again against the saved revision. All three geometry changes publish together in a newly generated UUID project in pinned owner-only storage; the old project, all media and every other clip are untouched. The response contains only redacted geometry and revision metadata. This is the narrow saved-snapshot subset of browser CUT-15 Slide, not a generic transaction, linked editing, or arbitrary media/command access mode.

### Track mixer gain in a new project copy

`--enable-track-gain-preview` exposes `preview_track_gain(project_id, track_id, gain_tenths_db, expected_revision)`. The value is an exact signed integer in tenths of a decibel, from −360 to 120 (−36.0 to +12.0 dB), for a single unlocked non-caption audio or visual track. For example, `-65` is −6.5 dB; `0` removes any saved gain override to match the native mixer. Requests outside the range, fractional/bool wire values, no-ops and caption or locked tracks are rejected rather than clamped. The result contains saved and requested gains, not track names, audio meter readings or loudness estimates.

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-track-gain-copy SOURCE_ID TRACK_ID SIGNED_GAIN_TENTHS_DB sha256:REVIEWED_REVISION
```

This exclusive mode adds `apply_approved_track_gain_copy` with the exact same approved fields. Its one atomic UUID publication changes just the selected track's native gain and the project ID in the new copy; mute, solo, other tracks, clip timing, all assets and the original file are unchanged. Neither preview nor application reads or renders audio. This is a saved metadata operation, not an audio effect, render or loudness tool.

### Track mixer solo in a new project copy

`--enable-track-solo-preview` exposes `preview_track_solo(project_id, track_id, audio_solo, expected_revision)`. It requires an exact JSON boolean on an unlocked non-caption saved track and returns the saved/target solo states without accessing audio. A no-op is rejected. Solo is independent of mute: a muted track may store a solo flag but cannot activate the effective solo gate.

```sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \
  --approve-track-solo-copy SOURCE_ID TRACK_ID true sha256:REVIEWED_REVISION
```

Use `true` or `false` exactly as the startup argument. The exclusive host can call `apply_approved_track_solo_copy` with the same exact reviewed project, track, Boolean and revision. It only changes the copied track's native `audioSolo` value: `true` is saved and `false` removes the override. One atomic new project ID is published under owner-only pinned storage; no original write, mute, gain, effect, media or export changes. The browser mixer already uses this storage behavior.

### Track mute/visibility in a new project copy

\`--enable-track-mute-preview\` exposes \`preview_track_mute(project_id, track_id, muted, expected_revision)\`. It requires a strict JSON Boolean and an unlocked saved audio, visual or caption track. A no-op is rejected. The editor's own meaning of the native field is preserved: it mutes an audio track, hides a visual track and gates its audio, or hides a caption track. Solo and gain are not changed. Muting a track with a solo flag can change which tracks are effectively heard, without clearing that solo flag.

\`\`\`sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \\
  --approve-track-mute-copy SOURCE_ID TRACK_ID true sha256:REVIEWED_REVISION
\`\`\`

Use \`true\` or \`false\` literally. The exclusive mode also exposes \`apply_approved_track_mute_copy\` with the exact approved project, track, Boolean and saved revision. One owner-only pinned UUID copy is published without replacing existing files. The only selected track value changed is its explicit native \`muted\` Boolean; project identity changes for the copy. Responses do not include names or media. There is no original write, audio processing or concealment of any copied source asset.

### Clip volume in a new project copy

\`--enable-clip-volume-preview\` exposes \`preview_clip_volume(project_id, clip_id, track_id, volume_percent, expected_revision)\`. The exact desired whole-number volume is 0–200 percent, matching the browser inspector (native storage 0–2). The returned previous value is the native scalar so an existing fractional percentage is not rounded away. The clip must be audio or saved video with declared audio, on its exact unlocked track. Retimed, linked, detached, caption, silent video and unsupported clips are outside this mode. It does not inspect original media or read meters. Requests for the same value are rejected.

\`\`\`sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \\
  --approve-clip-volume-copy SOURCE_ID CLIP_ID TRACK_ID VOLUME_PERCENT sha256:REVIEWED_REVISION
\`\`\`

This exclusive host also exposes \`apply_approved_clip_volume_copy\` for the exact approved tuple. A wholly new UUID project is published atomically in the pinned owner-only projects directory. Only its project ID and the selected clip's explicit \`volume\` field change. All existing fades, effects, track settings, timing, original files and referenced media are preserved. This is saved metadata only, with no editing of media, rendering, or output claim.

### Ordinary clip opacity in a new project copy

\`--enable-clip-opacity-preview\` exposes \`preview_clip_opacity(project_id, clip_id, track_id, opacity_percent, expected_revision)\`. It accepts one whole-number 0–100 percent value, matching the ordinary inspector control (native scalar 0–1). The clip must be an ordinary image or video on the exact unlocked non-caption visual track. Keyframes, links, retiming, masks, transitions, opacity-affecting fades, effects and special compositor settings are refused; so are other clips overlapping on that track. Neither a resulting composited alpha nor rendered frame is claimed. A no-op or invalid exact value is rejected. The reported old value is the native scalar.

\`\`\`sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \\
  --approve-clip-opacity-copy SOURCE_ID CLIP_ID TRACK_ID OPACITY_PERCENT sha256:REVIEWED_REVISION
\`\`\`

This exclusive mode adds \`apply_approved_clip_opacity_copy\` for that exact approved tuple. One new UUID project, with only the selected native \`opacity\` field changed, is published atomically in pinned owner-only storage. This does not remove or reveal content, render pixels, open media, accept a destination, or alter the original project, source assets or other state.

### Ordinary clip brightness in a new project copy

\`--enable-clip-brightness-preview\` exposes \`preview_clip_brightness(project_id, clip_id, track_id, brightness_percent, expected_revision)\`. Brightness matches the existing inspector field and accepts a strict signed integer −50 to +50 (native −0.5 to +0.5). This is not exposure in stops, white balance, a LUT, or a grade. Eligibility is the same ordinary unlocked image/video subset as opacity; composite, animated, faded, overlapping, retimed or linked clips are refused. It reports the old scalar and requested percentage, never pixel data.

\`\`\`sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \\
  --approve-clip-brightness-copy SOURCE_ID CLIP_ID TRACK_ID SIGNED_BRIGHTNESS_PERCENT sha256:REVIEWED_REVISION
\`\`\`

This exclusive mode adds \`apply_approved_clip_brightness_copy\` for the exact approved tuple. The new UUID project changes just the selected native \`brightness\` scalar; opacity, timing, track, other state and original files are unchanged. It publishes at most one owner-only pinned new project, without reading assets or rendering any effect. No-op or out-of-range values are refused rather than silently rounded or clamped.

### Ordinary clip uniform scale in a new project copy

\`--enable-clip-scale-preview\` exposes \`preview_clip_scale(project_id, clip_id, track_id, scale_percent, expected_revision)\`. The exact whole-number range is 5–400%, matching the inspector size field and native uniform 0.05–4 scalar. No X/Y position, crop, aspect, rotation, opacity, brightness or timeline changes are implied. The same ordinary image/video subset as opacity and brightness is required; locked tracks, linked/retimed clips, animating transforms, masks, compositing/effects and overlapping clips are refused. Requests for an unchanged value or outside the range are rejected.

\`\`\`sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \\
  --approve-clip-scale-copy SOURCE_ID CLIP_ID TRACK_ID SCALE_PERCENT sha256:REVIEWED_REVISION
\`\`\`

This exclusive mode exposes \`apply_approved_clip_scale_copy\` for the same exact tuple. It publishes one new UUID in the pinned owner-only projects directory without overwriting. Only the selected copied clip's native \`scale\` scalar changes; original data and source media are untouched and no media is read or rendered. Read preview reports the prior scalar and requested percentage, not a pixel-size prediction.

### Ordinary clip rotation in a new project copy

\`--enable-clip-rotation-preview\` exposes \`preview_clip_rotation(project_id, clip_id, track_id, rotation_degrees, expected_revision)\`. It accepts a strict signed integer from −180° to +180°, matching native degree storage and the inspector. It does not round, wrap, or clamp the requested angle. A previously saved fractional degree is reported as-is. The same ordinary image/video eligibility as opacity, brightness and scale applies; locked, linked, retimed, keyframed, masked, composited, transitioned, faded or overlapping same-track clips are refused.

\`\`\`sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \\
  --approve-clip-rotation-copy SOURCE_ID CLIP_ID TRACK_ID SIGNED_ROTATION_DEGREES sha256:REVIEWED_REVISION
\`\`\`

This exclusive mode also exposes \`apply_approved_clip_rotation_copy\` for the exact approved tuple. It changes the selected clip's native \`rotation\` field and the new project's identity only. The pinned owner-only publisher never replaces any entry or alters the source project. Other transforms, all project settings and all media are untouched. This is metadata only: no render and no predicted visible pixels.

### Ordinary clip paired position in a new project copy

\`--enable-clip-position-preview\` exposes \`preview_clip_position(project_id, clip_id, track_id, x_percent, y_percent, expected_revision)\`. Both coordinates are required: they are the inspector's independent whole-number X and Y positions from 0 to 100 percent of the frame, stored as native normalized coordinates 0–1 (default 0.5 on each axis). Inputs outside the range, booleans, fractions, and exact no-ops are refused; this is not a drag, an anchor change, pixel prediction, scaling or cropping. The same ordinary image/video eligibility as opacity, brightness, scale and rotation applies.

\`\`\`sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \\
  --approve-clip-position-copy SOURCE_ID CLIP_ID TRACK_ID X_PERCENT Y_PERCENT sha256:REVIEWED_REVISION
\`\`\`

This exclusive mode also exposes \`apply_approved_clip_position_copy\` for the exact approved pair. Both coordinates are written together in a private pinned new UUID project, without overwriting or changing the source. Only \`x\`, \`y\` and the copied project ID change. The pair and current native scalars are returned as technical metadata without revealing any source path, clip name, pixels or media.

### Paired ordinary audio clip fades in a new project copy

\`--enable-audio-fades-preview\` exposes \`preview_audio_fades(project_id, clip_id, track_id, fade_in_frames, fade_out_frames, expected_revision)\`. Both nonnegative integer timeline-frame counts are required. Each may be at most \`floor(clip_duration_frames / 2)\`, the exact whole-frame subset of the native editor's half-duration bound. Zero clears that fade. The saved FPS converts the new values to seconds; previous saved seconds are returned as-is because the inspector can save fractions of a frame. This only targets a single ordinary audio clip on its exact unlocked audio track. Same-track overlap, crossfade references in either direction, linked/detached/retimed clips and invalid source windows are refused.

\`\`\`sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \\
  --approve-audio-fades-copy SOURCE_ID CLIP_ID TRACK_ID FADE_IN_FRAMES FADE_OUT_FRAMES sha256:REVIEWED_REVISION
\`\`\`

The separate approved host exposes \`apply_approved_audio_fades_copy\` with the exact same reviewed pair. A pinned owner-only UUID copy changes only the selected clip's \`audioFadeIn\` and \`audioFadeOut\` seconds plus the new project ID. Nothing is read from audio or rendered by MCP, no crossfade is applied, no destination is accepted, and original projects, media, clip timing and other settings stay unchanged.

### Ordinary title font size in a new project copy

\`--enable-title-size-preview\` exposes \`preview_title_size(project_id, clip_id, track_id, font_size_px, expected_revision)\`. It accepts 16–240 whole native pixels, matching the title inspector range. An explicit saved native size is required to avoid guessing a default. Only ordinary text titles on the exact unlocked non-caption visual track qualify; masked, composited, overlapped, keyframed and other unsupported cases are refused. Caption styling is separate. The tool never accepts title text or reports a title, label, font name or result pixels.

\`\`\`sh
python -B cutstudio_mcp.py --data-root "$PRIVATE_LOCAL_FIXTURE" \\
  --approve-title-size-copy SOURCE_ID CLIP_ID TRACK_ID FONT_SIZE_PX sha256:REVIEWED_REVISION
\`\`\`

This separate approved mode adds \`apply_approved_title_size_copy\` for the exact same reviewed fields. One private pinned new UUID project preserves the internally stored title text, color, font, alignment, line spacing and timing and changes just the selected \`fontSize\` field. The old project is unchanged, no destination path is accepted, and neither preview nor apply performs rendering or font-file/media reads. The result reports only the redacted title size plan and project/clip identities.

### Ordinary title RGB color in a new project copy

Use the exclusive read-only mode --enable-title-color-preview with preview_title_color(project_id, clip_id, track_id, color_hex, expected_revision). Only explicit six-digit RGB (#RRGGBB) is supported, matching the opaque title color control. An exactly saved color is required. Same color regardless of hex case is a no-op; no color alias, opacity or caption control is included.

Start the separate --approve-title-color-copy SOURCE_ID CLIP_ID TRACK_ID '#4f3ce2' REVISION host to expose apply_approved_title_color_copy with the exact reviewed tuple (including the hex spelling). One successful approval produces a private new UUID copy, changing only the title color and project ID. Neither tool accepts or reports title text, reads fonts/media or renders. Locked, caption, animated, masked, overlapped or otherwise complex clips remain excluded.

### Approved atomic trim/omission batch in a new project

The default read-only preview_reduce_edit_batch previews 1–8 independent edits against one saved revision. To apply that exact plan, start the separate local --approve-reduce-batch-copy SOURCE_ID REVISION EDIT_LIST_JSON mode. The third argument is one quoted JSON list with the same trim/delete objects the preview accepted, not a file or an approval token. The whole ordered list is approved: a different order, clip ID or bound requires a new operator approval. No remote service or media is opened by the tool.

Only shortening trims and non-ripple omissions are supported. Each must target a distinct eligible unlocked clip. Transitions/linked edits and dependent commands are outside this scope. The host reruns the same preview against the pinned source, then applies all edits as one UUID copy or publishes nothing. The original bytes never change; the source project is the recovery point, not an in-place undo stack. The structured reply includes the independent plans and final clip count/duration; project content, destination paths and media never appear in it.

### Approved local MP4 / ProRes MOV / PCM24 WAV job: poll and cancel

The separate --approve-range-render-job SOURCE_ID IN OUT PRESET REVISION mode exposes start_approved_range_render_job, get_approved_range_render_job and cancel_approved_range_render_job. It keeps the previous synchronous render mode intact. Only the exact approved tuple is accepted. The start reply includes an opaque job ID; polling and cancellation must include that ID and the same tuple. One submission consumes the approval even if the job is later cancelled or fails.

The async MP4/WAV job allows at most 300 frames (10 seconds), ProRes 422 at most 60 frames (2 seconds), and ProRes 4444 alpha at most 30 frames (1 second), within a saved timeline of at most 360 frames (12 seconds), at 1280×720 SDR / 30 fps. It allows up to three registered H.264 MP4 inputs (optional AAC), each at most 12 seconds and 16 MiB, with verified packet limits. Pinned owner-only project/media/output directories, at most four ordinary clips, two visual tracks, a 16 MiB result cap and a 20-second native encoder wall limit still apply. The synchronous proof retains its separate 60-frame range, 90-frame timeline and 6-second input limits. No project content, media bytes, paths, commands, export destination or live-server job IDs are returned or accepted. These jobs are in-memory; no resume, global job access, file download, general render settings or persistent queue is provided.

The picture/audio presets are mp4, mp4Hd1080, prores422 and prores4444Alpha; wavPcm24 is audio only (48 kHz stereo PCM24). One approval cannot be reused for any other preset, range, or revision. WAV uses the same narrow verified H.264/AAC input inventory, requires at least one potentially audible selected clip under the editor’s mute/solo/volume rules, and does not accept additional file types. The returned preset identifies whether the private UUID receipt refers to a .mp4, .mov, or .wav. Exact WAV verification checks 1,600 samples per 30fps timeline frame, sample rate, stereo channels and 24-bit PCM, with no video stream.

Progress is 0 while queued/staging, the actual bounded native encoder percentage up to 98 while encoding, 99 while probing the result, and 100 only after verifying and publishing it. MP4 verification checks H.264 and AAC streams plus exact video size, frame rate, packet count and duration. ProRes uses the ordinary native range renderer, then independently reads back a standard apcn 10-bit 4:2:2 video stream and 48 kHz stereo PCM24. Each decoded video timestamp and audio sample-block timestamp must be consecutive from zero; the exact audio count is 1,600 samples per approved frame. The explicitly approved prores4444Alpha preset additionally verifies standard ap4h video and an alpha-bearing format on each decoded 4:4:4 frame. It needs a visible source intersecting the range and obeys the same registered H.264 input restriction: it can retain timeline transparency from placement and opacity, not load arbitrary alpha media. No custom settings, extra streams or longer ProRes jobs are enabled. The receipt is only an opaque published ID and byte count. Cancellation before publication suppresses the file and signals the running native encoder; an already running bounded probe can finish before terminal cancelled state. Cancellation after verified publication never deletes the file. Closing the host cooperatively cancels its active job and waits for private staging cleanup.

Use the separately approved mp4Hd1080 preset for a saved 1920×1080 / 30 fps project. It uses the ordinary native H.264/AAC MP4 renderer at the saved size, not a 720p output or upscaling mode. The range is limited to 30 frames (1 second), project to 90 frames, and inputs to one registered SDR H.264 MP4 up to 3 seconds / 8 MiB, one visual track and two ordinary cuts. The base mp4 preset still accepts only 720p projects. The private result verifier requires every decoded 1080p picture at its exact 30 fps position and continuous 48 kHz stereo AAC-LC audio across the declared program range; AAC encoder padding does not extend that range. No 4K, long-form source, or unapproved change to picture size is accepted.

Use PRESET framePng for a single composed timeline frame, with OUT exactly IN+1. The same approved private source and duration caps apply; a visible video clip must intersect the frame, and text titles, effects and other out-of-scope dependencies are not read out or rasterized. The native PNG-sequence compositor writes one lossless RGBA frame into private staging. The server accepts only the corresponding app-generated member, independently verifies one 1280×720 RGBA PNG, and publishes it under a private UUID .png. Nothing is sent to a model, and the MCP result includes no image bytes, title text, archive, or path. A future model handoff requires separate authorization.

### Approved atomic transform/mix batch

The exclusive --enable-property-batch-preview host adds preview_property_batch with an exact saved project revision and one to eight typed steps. Each step specifies its exact clip and track and one of position, scale, rotation, opacity, volume, or audio_fades. The same clip may appear more than once only if the steps write disjoint fields. Native units and existing restrictions still apply: for example, position is paired 0–100% coordinates, rotation is whole degrees, and audio fades are paired whole frames on an ordinary audio clip. All steps are evaluated against the same saved snapshot. This is not a chained macro or an arbitrary field setter.

The separate --approve-property-batch-copy SOURCE_ID REVISION EDIT_LIST_JSON host adds apply_approved_property_batch_copy. The operator approves the exact ordered list. A failed step, duplicate field, change in saved revision, or unapproved list publishes nothing. Success makes one private UUID copy, preserving the original bytes, sources and all untouched settings. Responses contain only previous and target numeric native fields, exact IDs and revisions; null previous means the field was unset. No actual media or title text is opened or returned.

### Atomic cuts plus transform/mix transaction

Use --enable-mixed-transaction-preview for preview_mixed_transaction with plan containing separate nonempty cuts and properties lists, at most eight operations total. This combines the same native shortening/omission and ordinary property validators in one exact saved snapshot. An individual clip cannot be in both lists. Neither family can rely on the other to unlock a track, create space for a different clip, or remove a transition or overlap before validation.

Use --approve-mixed-transaction-copy SOURCE_ID REVISION PLAN_JSON to apply the reviewed exact object; array order matters, JSON object key order does not. The original is never changed; the entire plan creates one new UUID copy or publishes nothing. It accepts no media, paths, arbitrary fields, arbitrary commands or live project edits. It does not implement chained commands, a saved undo queue or external model access.

### Saved analysis window

The opt-in --enable-analysis-window host exposes inspect_saved_analysis_window. Supply exact saved project ID/revision and half-open frame bounds (600 frames maximum), optionally limit (1–16) and offset (0–180). This is a read-only snapshot for editing agents: it gives clip/track IDs, overlap with the requested range, saved timing and per-revision numbered source slots so repeated references can be correlated. A slot is not an asset ID and cannot be submitted as a media path. Only source slots in the requested page are described.

The result includes bounded saved dimensions, duration, declared audio, allowlisted codec/channel metadata, a saved integral clock hint where available, and numeric stored timecode components. Colon versus semicolon is notation only, not a new drop-frame or source sync calculation. Unset facts stay unknown. Clip source-in is in project-frame units, not a native source frame number. No original IDs, media URLs, proxy paths, title text, labels, tags such as camera/reel names, or media bytes are returned. Layout and approved-job shape indicators are metadata-only, not codec availability, playback compatibility or permission to render. No media directory is opened, and no model is called.

### Assemble a bounded silent shot sequence

Enable --enable-shot-sequence-preview to list_shot_sources and preview_shot_sequence at an exact saved project revision. The catalog includes unused registered sources and returns their original 1-based saved source slot (the same numbering as the analysis window), with the saved safe frame count and dimensions. Only silent video with a saved integral source clock matching the project fps qualifies. No actual source files, codecs or paths are read or probed.

Specify one unlocked, unmuted, ordinary visual track, destination start frame, and one to six ordered objects with source_slot, source_in_frame and source_out_frame_exclusive. Each half-open source interval becomes an adjacent shot. The total is limited to 300 frames. Existing visible program clips on any visual track cannot overlap the destination; existing audio is retained. No cross-track relocation, ripple, overwrite, effects, title insertion, or implicit duration conversion is allowed.

The separate --approve-shot-sequence-copy SOURCE_ID TRACK_ID DESTINATION_FRAME REVISION SHOTS_JSON host additionally exposes apply_approved_shot_sequence_copy. The exact approved source slots, frame bounds, track, start and list order are required. It creates one private project with new clip UUIDs and leaves the original unchanged. Receipts do not include names, actual asset IDs, paths, pixels or media. Its output is an editable saved project, not a render or evidence that a registered source is still present.

### Place one exact registered PCM WAV window

Enable --enable-pcm-placement-preview for list_pcm_placement_sources and preview_pcm_placement. Source slots are the same exact-revision 1-based positions used by the analysis and shot catalogs. Eligible sources are saved registered 48 kHz PCM WAV, mono or stereo, with an existing original sample-count record. No media is reopened. A conservative addressable upper sample bound accounts for the native timeline's frame rounding. Both source endpoints must be exact multiples of 48000/project_fps samples; the destination is an exact frame on an unlocked, unmuted audio track not excluded by solo. Up to 300 frames can be added into a free interval on that track. Other tracks may still contribute their existing program audio.

Use --approve-pcm-placement-copy SOURCE_ID TRACK_ID SOURCE_SLOT IN_SAMPLE OUT_SAMPLE DEST_FRAME REVISION to allow one exact placement via apply_approved_pcm_placement_copy. The new project contains one fresh audio clip at the reviewed source samples and destination frames. It does not move or remove any existing clip, change any gain setting, generate audio, or alter the source project. No names, raw asset IDs, paths, audio bytes or files are returned. The native program mixer still controls rendered amplitude.

### Assemble one synchronized A/V sequence

Enable --enable-av-assembly-preview to access the saved PCM/silent-shot catalogs and preview_av_assembly. The request is bound to one exact saved revision. The assembly object provides video_track_id, audio_track_id, destination_start_frame, the ordered shots, and pcm_source_slot, pcm_source_in_sample, pcm_source_out_sample_exclusive. The tracks must differ and both native free-interval guards must pass. The PCM window is frame-grid aligned and must exactly match the silent shots' combined frame span; no padding, rate change, ripple, audio mixing changes or automatic sync analysis is applied.

Start --approve-av-assembly-copy SOURCE_ID REVISION ASSEMBLY_JSON to expose apply_approved_av_assembly_copy for exactly that object and revision. All new visual clips and the one audio clip are published in one distinct private project or none. The old project and all media stay unchanged. Tools read no media, have no live editor effects, and return no original media IDs, paths or content. This assembles already selected source ranges, not semantic footage analysis.

### Set exact saved export In/Out marks in a new project

Enable --enable-export-range-marks-preview for preview_export_range_marks at one saved project ID/revision. Bounds are whole frames, beginning inclusive and ending exclusive, within the program duration used by native range export (participating matte tracks do not extend the program). The prior mark pair is shown as ready, incomplete, invalid, or unset. This changes no media, playhead, marker, or file.

Use --approve-export-range-marks-copy SOURCE_ID IN_FRAME OUT_EXCLUSIVE REVISION for apply_approved_export_range_marks_copy. Only the reviewed mark pair may be set. It replaces the copy's exportRange, not any named timeline markers, and preserves the original bytes and all other copy fields. Existing export-range tools in the app can use these saved marks after reopen. This tool does not export, read media, accept a destination, or grant render approval.

### Ordinary video constant speed or silent freeze

Enable --enable-video-clip-retime-preview and provide exact project, clip, track and revision plus a setting. Use {"mode":"speed","rate_percent":125} for 50, 75, 125, 150 or 200 percent continuous playback at a fixed rate, or {"mode":"freeze","timeline_frame":35} to hold the visible frame from a position within the original clip. Only previously 1×, otherwise ordinary video with an imported same-rate integral frame-count hint qualifies. Existing source In, timeline placement and duration stay fixed. Faster playback needs more source frames; the native validator rejects insufficient source. Freeze uses one source frame and is silent. Masks, interpolation/curves, linked media, transitions, substantial effects and existing retiming are not silently removed.

Use --approve-video-clip-retime-copy SOURCE_ID CLIP_ID TRACK_ID REVISION SETTING_JSON to apply exactly the reviewed operation inside one private new UUID project. The result publishes no media and changes no original files. No source files are opened by the tool; a native render or preview can still independently reject unavailable media.

### Native picture fade-in / fade-out

Use the exclusive --enable-video-fades-preview switch for the redacted
preview_video_fades tool. The write mode is
--approve-video-fades-copy SOURCE_ID CLIP_ID TRACK_ID FADE_IN_FRAMES FADE_OUT_FRAMES REVISION.
Only the approved project, clip, track, pair of whole-frame durations and
saved revision may be used once. The host adds a UUID project copy with
only the native fadeIn/fadeOut seconds changed (frames divided by project
fps); zero disables the corresponding fade. Each duration is bounded by
half the clip's frame count. Existing audio fades, timing and media are
unchanged. The default host continues to expose no writer. This mode
does not render, download or read any source media.

The eligible target is one ordinary video or image clip. Linked or
retimed media, transitions, another clip overlapping it on the same
track, dynamic opacity or transform keys, masks and other compositing
dependencies are not accepted. It is a picture fade, not an audio fade
or a transition between clips.

The Mac Chrome QA applies six-frame fades using the manual inspector and
via a separately approved official SDK host. The private 720p30 native
ProRes4444 outputs agree on all 18 decoded RGBA64 frame hashes and exact
28,800 stereo PCM24 samples. A separate alpha-plane read checks the
rise from zero, plateau, and fall at the expected frame boundaries.

### Whole-program native output timing (OUT-04)

`--approve-long-output-plan PROJECT_ID REVISION FORMAT SIZE RATE` enables the
read-only `inspect_approved_long_output_plan` for exactly that saved project
revision and chosen native output format, raster size and output rate. Use
`native` for the project's own size or rate; explicit sizes and rates are the
ordinary editor's choices. The report uses the same native end-time, output
cadence and raster sizing and checks saved source-window bounds. It returns the
aggregate program duration, output frame/sample counts and raster pixel-frames,
and static native limits (30-minute program/encoder timeout, 4GiB import file,
track/clip/media counts). These are not a memory, storage or elapsed-time
estimate or source availability confirmation. No source files, IDs, paths,
labels, visibility counts, render requests, codec/effect probes or file writes
are included. Complex variable timing is outside this plan's scope.
The 600-second 4K30 metadata example is evaluated without any media directory;
a separate one-second native browser output verifies the chosen 720-square
24fps profile. No long MCP rendering is enabled.

### 1.0 feature-ID routing catalog

In the same optional capability-report host, call `list_feature_mcp_routes`
(no arguments) to discover the 188 stable 1.0 feature IDs, Korean feature
names, and partial/unlinked/unmapped scope. Then call `get_feature_mcp_route`
with a single exact `feature_id`, e.g. `{"feature_id":"MSK-05"}`. The
result lists only explicitly associated implemented mode flags and actual
registered tool names, actual parser metavariables in required positional
order, media-access and approval requirements, and native scope constraints.
A null flag means an ordinary default read-only tool. A verified copy mode
may also show an existing nonmutating preview with identical native tool
binding. Choose **one** exclusive mode in a separate operator-managed local
session and check that session's `tools/list` and input schema. Symbolic
startup fields are not actual IDs, hashes, tokens, or approvals.

The index is a checked-in 1.0 specification snapshot, not a runtime workbook
or project scan. Partial means bounded linked tools only, including diagnostic
or plan-only tools. None implies complete feature parity. The four explicitly
unlinked feature IDs have no route; unrecognized IDs fail closed and are not
echoed. No API opens media, starts another session, approves, edits, renders,
or reads browser state.
