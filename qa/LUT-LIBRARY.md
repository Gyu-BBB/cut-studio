# PST-11: 3D LUT 라이브러리

맥 브라우저 편집기의 **미디어 → LUT 라이브러리**에서 현재 프로젝트와 무관하게 라이브러리를 열 수 있습니다. 클립을 선택한 상태라면 **속성 → 이미지 보정 → LUT 라이브러리**에서도 열 수 있습니다.

1. **.cube 파일 추가**로 LUT를 등록합니다. 선택한 클립에 바로 적용하는 기존 **3D LUT 가져오기**도 같은 로컬 라이브러리에 등록합니다.
2. 항목을 골라 이름과 분류를 저장하고, 검색창과 분류 필터로 찾습니다. 같은 수치 데이터는 하나의 원본으로 보관합니다(파일의 TITLE·주석만 다른 경우도 같은 항목). 서로 다른 LUT의 이름이 같으면 파일 추가 시 번호를 붙이고, 이름 변경 중 충돌은 알립니다.
3. 타임라인의 영상/이미지 클립을 선택하고 라이브러리에서 **선택 클립에 적용**을 누릅니다. 지금 넣은 수정은 기존 클립 편집과 같이 실행 취소할 수 있습니다. 대상 트랙이 잠겨 있거나 프로젝트/클립이 바뀌면 적용하지 않습니다. 기존에 적용돼 있지만 카탈로그에 없는 LUT는 대상 클립에서 **이 클립의 LUT 등록**으로 다시 등록할 수 있습니다.
4. **목록에서 제거**는 라이브러리 항목만 내립니다. 실제 .cube와 ID는 그대로 유지하므로 사용 중인 클립, 저장 프로젝트, 자동 저장 복구 사본, 프리셋이 깨지지 않습니다. 파일을 다시 등록할 수 있습니다. 이 기능은 디스크 공간을 정리하는 파일 삭제가 아닙니다.

로컬 `data/luts/catalog.json`에는 이름·분류와 기존 콘텐츠 ID를 보관합니다. 기존 라이브러리 데이터가 없으면 등록된 수치 .cube 중 최대 500개를 처음 목록에 표시합니다(과거 이름은 새로 지정할 수 있습니다). 라이브러리 한도는 500개입니다. 사전에 지원하던 2–33 크기 3D LUT, 0–1 입력·출력, 파일 1.5MB 이내만 받으며 1D LUT/임의 경로나 웹 LUT 참조는 지원하지 않습니다. 원본·해시 검증을 위해 기존 파서를 재사용합니다.

검증: `PYTHONDONTWRITEBYTECODE=1 python3 qa/test_lut_library.py` 5개. `CUT_EDL_APP="$PWD" node qa/browser_lut_library.cjs` (Mac 독립 Chrome 헬퍼; `CUT_LUT_HELPER`로 경로 변경 가능)에서 합성 반전 LUT의 등록·중복·이름/분류·검색·두 번째 프로젝트에서 재사용을 확인했습니다. 목록 제거 후 첫 저장본, 복구 사본, 원본 파일과 두 번째 프로젝트 미리보기가 유지됐고, 그 프로젝트의 MP4를 디코딩해 목표 청록색(RGB 2, 255, 255)을 확인했습니다. 영어 UI 전환도 확인했습니다. 외부 영상 편집 앱의 LUT 호환은 별도 검증하지 않았습니다.

## Local MCP: detach an applied 3D LUT (COL-03 partial)

`--enable-lut-detach-preview` exposes read-only `preview_lut_detach`.
`--approve-lut-detach-copy SOURCE_ID CLIP_ID TRACK_ID EXPECTED_LUT_ID
REVISION` adds one `apply_approved_lut_detach_copy` approval. The exact
existing LUT reference must be a canonical lowercase 64-hex content ID
and match the revision-pinned clip. Like the native **LUT 제거** button,
this removes only the clip's LUT reference and its display label, in a
separate private project. No path, LUT contents, LUT upload/replacement,
file-existence assertion or source verification is exposed. Original
snapshot, media and LUT library are not modified. The tool refuses
complex compositing, links, retimes, known HDR, and unsupported effect
stacks. A mismatched or missing existing reference is an error.

Official SDK targeted tests cover the exact ID and revision, unknown
arguments, stale state, and one-shot publication. The Mac Chrome test
uploads a generated size-2 invert cube through the native library and
checks that the original cube and media bytes stay intact. Native
**LUT 제거** and approved MCP detachment match byte-for-byte within
decoded PNG and ProRes 4444 after save/reopen. Independent patch RGB:
PNG 51/204/170→204/51/85, MOV 50/203/169→204/51/85, alpha 255 unchanged.
This is not MCP parity for registering, replacing or mixing LUTs.
