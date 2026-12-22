# PRJ-06 · Native project migration review

Open **Project Open → Review older project JSON** and select a Cut Studio project file. Review reports the saved schema, missing media, unavailable fonts/LUTs/effects, and unsupported or changed authored fields. It adds empty defaults for missing markers and export range. A compatible file can be opened and saved as a new independent project copy; the upload and existing project are not overwritten. Review is read-only, and the copy endpoint checks the precise reviewed bytes before writing.

The earliest checked-in Cut Studio 0.2 server (`f772917`) already saves schema 1; current native schema is also 1. This is compatibility and copy migration for known older schema-1 authoring, not support for a fictional schema 0 or future versions. Media still must exist in the local asset library. Where available we match recorded asset name/kind/dimensions/duration/audio against the existing catalog; older JSON does not contain media hashes. Use the bounded project ZIP if media must travel too. Nothing is silently omitted by this migration flow. Reopening native projects outside this explicit migration UI is unchanged.

QA: use `node qa/test_project_migration_browser.cjs` on Mac Chrome. A 0.2 canonical project shape preserves its authored values and original bytes, rejects missing/unknown inputs and stale requests, and saves/reopens the fresh copy.

### 편집 값 차이와 개인정보 없는 검수 요약

검수 결과는 현재 버전에서 **빠지는 필드**와 **값이 바뀌는 필드**를
구분합니다. 모두 이전을 막는 문제입니다. 원본 미디어가 빠져 편집 값을
비교하지 못한 경우도 표시합니다. 자세한 차이가 100건을 넘으면 처음 100건만
보인다는 경고를 붙입니다. 이전 가능 여부는 세부 표시 한도의 영향을 받지
않습니다.

검수 창에서 사용자가 **개인정보 없는 검수 요약 저장**을 눌렀을 때만 JSON을
다운로드합니다. 포맷 버전, 사본 가능 여부, 비교 완료 여부, 표시된 누락·변경·기타
항목 수, 새로 붙을 비어 있는 기본 항목 종류만 포함합니다. 파일·프로젝트·미디어
이름과 경로, 프로젝트·미디어 ID, 원본 내용과 편집 값·필드명, 해시를 포함하지
않습니다. 요약을 저장하는 것만으로 프로젝트나 원본은 바뀌지 않습니다.
출력 시각의 검사 결과일 뿐이고 Adobe·Kdenlive 호환이나 원본 연결 상태를 이후에도
보증하진 않습니다.
