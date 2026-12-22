# MED-06: 승인된 짧은 영상 프록시

운영자가 로컬 비공개 저장소의 저장된 프로젝트 리비전, 타임라인에서 쓰는
미디어 ID, 원본의 정확한 SHA-256을 승인합니다. 기본 MCP 모드에서는
생성 도구가 제공되지 않습니다.

```sh
python cutstudio_mcp.py --data-root /absolute/private/data \
  --approve-short-proxy PROJECT_ID ASSET_ID REVISION SOURCE_SHA256
```

`apply_approved_short_proxy`는 같은 프로젝트 ID, 미디어 ID, 저장 리비전을
받습니다. 범위는 1 MiB 이하, 1초 이하, 320×180 H.264/YUV420P SDR
고정 30fps MP4(선택적 AAC-LC) 하나입니다. 입력 파일, 프로젝트, 메타데이터는
기존 파일 그대로 두며, 원본과 결과의 프레임 수·타임스탬프를 실제 검사합니다.
프록시는 운영자의 비공개 미디어 폴더에 한 번만 게시하고, 기존 파일을
교체하지 않습니다. 응답에 파일 경로나 미디어 내용은 없습니다.

재열기한 편집기에서 기존 프록시 미리보기 옵션으로 원본과 프록시를
전환합니다. 합성 6프레임 클립으로 맥 Chrome에서 실제 전환과 프록시
전환 중 내보낸 영상·음성이 전환 전과 같다는 것을 확인했습니다.
MCP의 프록시 토글, 일반 형식/해상도, 대기열 및 일괄 작업은 범위 밖입니다.

### Approved two-item local batch (MED-09)

Use `--approve-proxy-batch PROJECT_ID REVISION ASSET_A SHA_A ASSET_B SHA_B`
to pin exactly two distinct registered clips from one saved project. Each uses
the existing exact short-proxy proof: native source 320×180 H.264 SDR MP4 at
30 fps, at most one second and 1 MiB, with optional compatible AAC audio.
No model-supplied paths, IDs for unrelated work, media bytes, or filesystem
destinations. Source validation and no-overwrite are repeated for each item.

`queue_approved_proxy_batch` creates one held ordered batch.
`cancel_approved_proxy_batch_item` removes only a queued approved item;
`start_approved_proxy_batch` starts one FIFO worker for remaining items.
`get_approved_proxy_batch_status` reports held/running/complete phase and
the two per-item states. A held batch can be cancelled before starting;
running and terminal items cannot be cancelled. No resume or retry of the
same approval. On clean stdio shutdown queued work is cancelled and running
work is allowed to finish. The UI and MCP share queued-only cancellation
rules and native output semantics, but the local MCP worker is not a remote
controller for the browser's independent job queue.

Actual Mac QA:
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_proxy_batch_browser.cjs`
with `CUT_STUDIO_MCP_QA_PYTHON` pointing to the official SDK environment.
