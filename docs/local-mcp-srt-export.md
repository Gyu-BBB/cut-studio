# 로컬 MCP SRT 내보내기 (GFX-10)

`--enable-srt-export-preview`에서 `preview_srt_export`를 호출하면 정확한 저장본의 자막 트랙 수와 내보낼 자막 수를 확인할 수 있습니다. `scope`는 `all_caption_tracks`입니다. 앱의 SRT 메뉴와 마찬가지로 **음소거하거나 잠근 자막 트랙도 포함**하고, 일반 제목은 포함하지 않습니다.

파일을 생성하려면 운영자가 서버를 `--approve-srt-export SOURCE_ID all_caption_tracks REVISION`으로 시작합니다. 그 뒤 `apply_approved_srt_export`에 같은 `project_id`, `scope`, `expected_revision`을 보내면 됩니다. 승인 한 번에 파일 하나만 생성합니다. 원본을 변경하지 않고, 저장본이 바뀌었거나 대상 파일이 이미 있으면 쓰지 않습니다.

응답에는 파일 내용이나 경로가 아닌 `exportId`만 돌아옵니다. 실제 파일은 MCP 데이터 폴더의 기존 `mcp-render-output` 안에 `<exportId>.srt`로 생성됩니다. 이 폴더는 로컬 운영자의 소유이고 접근 모드가 0700이어야 하며 파일은 0600으로 생성됩니다. 브라우저와 같은 기본 SRT 포맷터를 쓰므로 편집 스타일은 포함하지 않습니다. MCP 모드는 맥의 `/opt/homebrew/bin/node`가 필요하며 네트워크나 원본 미디어를 사용하지 않습니다.
