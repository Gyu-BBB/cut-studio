# 로컬 MCP 연결 이미지 소스 바꾸기 (GFX-15)

기존에 원본이 연결된 이미지 클립에서 같은 크기의 등록된 PNG로 바꿀 수 있습니다. 원래 PNG를 대상으로 선택하면 앱의 **원래 이미지로 복귀**와 같은 동작을 합니다. 기존 효과·위치·크기·회전·불투명도와 원본 연결은 그대로입니다.

`--enable-linked-raster-source-preview`는 저장된 검증 대상의 메타데이터만 확인하며, 응답의 `filesVerified` 값은 false입니다. 실제 변경에는 아래처럼 PNG 바이트의 SHA-256과 저장본 리비전을 운영자가 정확히 승인해야 합니다.

```
--approve-linked-raster-source-copy SOURCE_ID CLIP_ID TRACK_ID PNG_ASSET_ID PNG_SHA256 REVISION
```

`apply_approved_linked_raster_source_copy`에 승인과 같은 `project_id`, `clip_id`, `track_id`, `target_asset_id`, `target_sha256`, `expected_revision`을 보내세요. `target_sha256`은 알고 있는 대상 PNG 파일에 `shasum -a 256 < target.png`를 실행해 얻은 소문자 64자리입니다. 도구에 파일 경로는 보내지 않습니다.

원본은 건드리지 않고 새 비공개 프로젝트 사본에서 현재 소스 ID만 바뀝니다. 프로젝트에 이미 등록된 같은 크기의 RGB/RGBA 8비트 비인터레이스 PNG만 허용합니다. 기존 원본·현재 소스·대상의 등록 정보와 PNG 헤더를 확인하고 대상 바이트를 승인값과 비교하며, 이미지 자체를 디코딩하거나 수정하지 않습니다. 이 기능은 Photoshop 스마트 오브젝트 파일을 실행하거나 교환하는 기능이 아닙니다.
