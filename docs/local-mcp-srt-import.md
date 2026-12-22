# 로컬 MCP SRT 가져오기 (GFX-09)

`--enable-srt-import-preview` 모드의 `preview_srt_import`에 저장된 프로젝트 ID와 리비전, `scope: "new_caption_track"`, 사용자가 제공한 `srt_text`를 보내면 추가할 자막 수를 확인할 수 있습니다. 파일 경로를 입력하지 않고, 응답에도 자막 본문이 돌아오지 않습니다.

실제 가져오기는 운영자가 로컬 서버를 `--approve-srt-import-copy SOURCE_ID new_caption_track SRT_SHA256 REVISION`으로 시작한 후, 같은 요청을 `apply_approved_srt_import_copy`로 호출합니다. `SRT_SHA256`은 원본 UTF-8 바이트의 SHA-256 앞에 `sha256:`을 붙인 값입니다. 예를 들어 `shasum -a 256 < captions.srt`의 첫 값을 사용하세요. BOM, 줄바꿈, 마지막 공백을 포함해 승인한 바이트와 요청이 같아야 합니다. 기존 프로젝트는 변경하지 않고, 승인 한 번으로 새 자막 트랙을 추가한 사본만 만듭니다.

브라우저와 같은 파서로 프레임 위치와 자막을 읽습니다. 이 MCP 경로는 192 KiB, 최대 180개 자막, 자막당 240 UTF-16 단위·16줄까지 지원합니다. 겹치는 구간, 추가 타임코드 설정, 일반 SRT 텍스트로 확인할 수 없는 태그나 제어 문자, 저장 시 변환될 자막은 거부합니다. 기본 SRT의 굵게·기울임·밑줄 표시는 브라우저처럼 제거하고 문구만 유지합니다. 자막 내용은 신뢰하는 로컬 MCP 클라이언트에만 입력하세요. 클라이언트가 도구 인수를 기록할 수 있습니다.
