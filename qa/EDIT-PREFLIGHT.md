# 1.0 프로토타입: 컷 분할 미리 검증

**읽기 전용 계획입니다.** `edit_preflight.preview_split(project_snapshot, request)`는 호출자가 이미 읽고 권한을 확인한 네이티브 v1 프로젝트 사본만 검사한다. 파일·렌더러·네트워크·편집기 상태에 접근하지 않으며 조작을 실행하지 않는다. MCP 등록, 명령 실행, 프로젝트 선택, 확인 UI, 챗봇/모델 호출은 포함하지 않는다.

```json
{
  "projectId": "projectA",
  "clipId": "clipA",
  "atFrame": 30,
  "expectedRevision": "sha256:<64 lowercase hex digits>"
}
```

- 네 입력만 허용하며 프로젝트/클립은 표시 이름이 아닌 기존 ID로 지정한다. `atFrame`은 **시퀀스 절대 정수 프레임**이며 두 클립 경계의 안쪽이어야 한다. 프레임 구간은 모두 `[In, Out)`이고 소스 프레임도 시퀀스 FPS 눈금을 쓴다.
- `snapshot_revision(project)`은 정렬된 키, 축약 구분자 `(',', ':')`, `ensure_ascii=False`, `allow_nan=False`인 Python JSON의 UTF-8 SHA-256에 `sha256:`을 붙인다. 저장된 동일 사본 또는 서버가 이미 정규화한 동일 사본 중 **하나를 일관되게** 사용한다. 원본 JSON의 키 순서·공백은 영향 없지만 값의 변경이나 정수/실수 표현 차이는 버전을 바꾼다. 최대 4 MiB인 스냅샷만 처리한다.
- 브라우저의 수정 카운터, 디스크 수정시간, 향후 승인·실행 토큰과는 다르다. 프로젝트가 달라지거나 같은 ID의 다른 사본이면 `PROJECT_MISMATCH` / `STALE_REVISION`을 반환한다. 이 결과는 조회한 사본에만 유효하며 서버 상태를 잠그거나 예약하지 않는다. 실행 단계가 별도로 생긴다면 승인 후 **권위 있는 원본에서 원자적으로 같은 revision과 모든 보호 조건을 다시 검사**해야 한다. 프로토타입에는 실행 기능 자체가 없다.

## 결과

성공: `ok:true`, `kind:"split_preview"`, 프로젝트 ID·스냅샷 revision·클립 ID·FPS·분할 프레임, `before`, 그리고 `changes` **왼쪽·오른쪽 순서**. 각 행은 종류, 미디어 ID, 트랙 ID, 시퀀스·소스 In/Out 프레임을 반환한다. 왼쪽은 원래 클립 ID, 오른쪽 ID는 아직 만들지 않았으므로 `null`이다. 소스·타깃은 바꾸지 않으며, 저장 파일과 입력 객체도 바꾸지 않는다. 이 예상표는 실행 가능한 편집 payload가 아니다.

	Source [9,69), sequence [15,75), split at 30:
	  left  sequence [15,30), source [9,24)
	  right sequence [30,75), source [24,69)

실패: `{"ok":false,"error":{"code":"…","message":"…"}}`. 주요 코드: `BAD_REQUEST`, `BAD_SNAPSHOT`, `PROJECT_MISMATCH`, `STALE_REVISION`, `CLIP_UNKNOWN`, `TRACK_LOCKED`, `LINKED_MEDIA`, `UNSUPPORTED_KIND`, `TRANSITION_UNSUPPORTED`, `KEYFRAMES_UNSUPPORTED`, `FADES_UNSUPPORTED`, `AUDIO_EFFECT_UNSUPPORTED`, `FRAME_NOT_INTERIOR`, `SOURCE_WINDOW_INVALID`, `CLIP_LIMIT`.

지원 범위는 단순 영상·오디오 한 클립의 분할이다. 영상/오디오 분리본·링크, 명시 전환과 연결된 오디오 크로스페이드, 겹침 디졸브, 동작·변형·마스크 키프레임, 페이드, 활성 오디오 효과, 빈 조각과 180개 클립 한도는 이 프로토타입에서 거절한다. 텍스트와 이미지는 수동 UI에서 계속 편집할 수 있으나 이 명령에는 넣지 않았다.

## 기존 UI와 검증

기존 브라우저 **분할(D)** 은 새 정수 프레임 계산 함수 `splitGeometry`를 재사용하되 동작·변형·마스크 키를 나눠 보존하는 기존 경로를 유지한다. Python 미리 검증과 JS 계산기는 24/25/30/50/60fps, 긴 소스 오프셋, 경계 사례 공유 fixture로 결과를 비교했다. 스냅샷 미리 검증의 보수적인 제한을 수동 UI에 새로 강제하지 않는다.

- `python3 -B qa/test_edit_preflight.py`: 읽기 전용 결정성, 현재/오래된 스냅샷 비교, 오류 모음.
- `node qa/test_split_geometry.cjs`: 같은 입력으로 브라우저용 정수 프레임 계산과 예상표 비교.
- `node qa/test_split_geometry_browser.cjs`, `node qa/test_three_point_browser.cjs`: 격리 Mac Chrome에서 일반 분할 애니메이션 유지/저장/Undo·Redo 및 기존 세 점 편집 흐름 회귀 확인.
