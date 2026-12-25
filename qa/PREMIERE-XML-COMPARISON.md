# XCH-03: XML 왕복 선언 메타데이터 비교 준비

Premiere 호스트 없이 확보 가능한 범위의 독립 비교기입니다. **실제
Premiere 앱 왕복은 아직 검증하지 못했습니다.** 이 기능은 두 문서에서
선언된 값의 차이를 검출할 뿐, 두 XML이 실제 Adobe 앱에서 나왔는지,
영상·음성 또는 실제 연결 파일이 같은지를 검증하지 않습니다.

## 사용

권한이 있는 FCP 7 XML 원본과 재저장/내보내기 XML을 각각 로컬 일반
파일에 보존합니다. 지원되는 것은 4개 이하 영상 트랙, 전체 32개
이하 단순 하드컷, 32개 이하 시퀀스 점 마커, 정수 24/25/30/50/60
fps의 NDF입니다. UTF-8 각각 최대 64 KiB이며 XML v4/v5의 엄격한
네이티브 출력 구조 또는 단일 project/children/sequence 형태입니다.

```
python -B -m qa.premiere_xml_comparison before.xml after.xml
```

종료 0은 두 XML의 검증 대상 선언이 모두 일치, 1은 선언 값의 차이,
2는 파일/구조/안전성 제약으로 거부입니다. 소스 파일은 한 번도 열지
않고, 이름·경로·원본 XML·마커 이름을 결과에 넣지 않습니다. 시퀀스
해상도/시간 원점/프레임 속도/이름과 선언 길이, 트랙 순서/이름/상태,
컷별 시작/끝/소스 In·Out, 소스 URI 지정/파일 이름/해상도/길이,
점 마커 시간/이름을 구분해 검사합니다.

파일 ID와 클립 ID 자체는 의미상 비교하지 않지만, 각각 유효하고
참조가 명확해야 합니다. 로컬 `file:` URL의 빈 호스트 또는
`localhost`와 퍼센트 UTF-8 인코딩 차이만 같은 URL로 해석합니다.
다른 경로를 같은 원본으로 간주하거나 경로를 열지 않습니다. 외부
DTD/엔터티 선언, 네트워크 URL, 오디오 트랙이나 소스 오디오 선언,
링크, 변속, 전환, 필터, 중첩, 불명확한 파일 ID, 지원되지 않은 태그,
프레임 수 불일치 및 중복 필드는 모두 거부합니다. 지원되지 않은
실제 Premiere XML은 진단하지 않고 거부합니다 (손실을 숨기지 않음).

## 승인된 로컬 MCP 사용

운영자가 직접 하나의 JSON 문서를 UTF-8로 만들고, 다음 세 키만
넣습니다. XML 문자열은 각각 정확한 원본 문서입니다.

```json
{"schema":"cut-studio-premiere-xml-comparison-v1","beforeXml":"<xmeml ...>...</xmeml>","afterXml":"<xmeml ...>...</xmeml>"}
```

위는 구조 예시이며 생략된 XML 그대로는 동작하지 않습니다. 승인된
개인 데이터 루트의 `mcp-media-import/<32자리 토큰>.json`에 일반
단일 링크 소유자 전용 파일(0600)로 준비하고 그 정확한 SHA-256을
직접 승인합니다. 최대 JSON 256 KiB. CLI 승인 플래그:

```
--approve-premiere-xml-comparison STAGED_TOKEN PAIR_SHA256
```

그 단일 모드의 `get_approved_premiere_xml_comparison` 도구에
`approval_id`만 주면 CLI 비교기와 같은 선택된 선언 비교 결과를
얻습니다. 승인 토큰/해시 오류, 링크, 공개 읽기 파일 또는 스키마
외 데이터는 거부하고, 추가 경로 인수로 다른 파일을 선택하지
못합니다. 기존 프로젝트/미디어는 변경하지 않습니다. 별도 호스트
승인이나 설치 없이도 실제 XML의 안전한 범위에서 비교 준비가
가능해졌지만 XCH-03의 기본 기능 완료가 아닙니다.

## 검증

- Cut Studio의 실제 `exchange.export_xml` 및 `exchange.import_xml`
  (원본은 열지 않고 명시된 합성 메타데이터로만 relink)에서 V1 3–13,
  18–28, V2 31–37 프레임의 3개 컷, 소스 In·Out 및 2개 점 마커를
  독립 비교기의 예상값과 대조.
- ID 변경, 반복된 파일 참조의 정의 순서, URL localhost 변경,
  xmeml 4 / project wrapper는 허용되는 범위에서 정확히 일치.
- 7개 선언 변경 유형을 실제 XML에서 각각 찾아 불일치로 판정;
  전환/오디오/필터/외부 URL/DTD/중복 ID/누락 참조 등 범위 외 XML 거부.
- 실제 로컬 MCP SDK에서 기본 모드에 신규 도구가 없음, 승인 모드
  활성화와 비교 결과, 잘못된 승인 ID/경로 인수/변조/unsafe XML
  거부, 입력 파일 및 기존 프로젝트 무변경 검증.
- 이 검사는 synthetic XML에 대한 메타데이터 증거뿐입니다.

### Explicit linked A/V metadata comparison (operator CLI only)

The default picture-only comparison and existing MCP route remain unchanged.
For ordinary connected picture and audio cuts from the same A/V original,
use a separate explicit comparison mode:

```sh
python3 qa/premiere_xml_comparison.py --linked-av before.xml after.xml
```

This strict **metadata-only** scope is one video track plus one audio track,
up to 32 reciprocal hard-cut pairs, integer 24/25/30/50/60 fps, matching
source/canvas geometry and NDF clock, declared XML audio sample rate 48 kHz,
depth 16, one/two source channels and two output channels. Each pair must
agree on timeline placement, trim, duration and exact source URI label and
metadata. Every self/peer link must reciprocate with correct media type,
track and clip ordinal; rewritten incidental IDs or file-reference order
do not affect a matching result. Optional point markers and descriptive
labels are compared. An authored outer project-wrapper name is compared
separately (including present versus absent), without returning the label.
A direct root sequence and an unnamed project wrapper are equivalent;
incidental wrapper IDs remain ignored. The default picture-only projection
is unchanged. Audio edits not exactly paired, extra tracks,
transitions, filters/gains, unknown fields, unsafe URI/DTD, unavailable
references or contradictory geometry are refused, not silently omitted.

The report contains only comparison booleans, bounded pair counts and
scope flags; original names, labels, paths, IDs or media are never returned.
The two explicitly selected input XML documents are read with the existing
bounded no-follow CLI reader. No source URI is opened, resolved or fetched.
The linked graph is verified as declared XML metadata only: this does not
establish Premiere host execution, native .prproj import/export, media
identity, actual audio properties or rendered equivalence. Exit status 0
means the selected metadata matches; 1 means valid but mismatched data;
2 means invalid, unavailable or unsupported selected scope.

Five compact tests used independently authored XML, native data-only
serializer and relink cross-check, semantic ID/file declaration rewrites,
actual metadata differences and malformed/contradictory link cases. No
host, media, SDK or external process was used for these tests. The default
picture-only comparator still refuses linked A/V XML and is not broadened.

A separate, tiny CLI subprocess witness is prepared for the fixed owned Mac
checkout (not an actual host/SDK test):

```sh
CUT_STUDIO_QA_PREMIERE_LINKED_XML_CLI=1 \
/opt/homebrew/bin/python3 -I -S -B qa/premiere_linked_xml_cli_witness.py
```

It authors four independent synthetic XML files in a new owner-only
`/private/tmp` directory and invokes the exact local CLI five times. Parent and each CLI
child use isolated Python with site loading and bytecode writes disabled
(`-I -S -B`); only the exact owned project root is added to the trusted
stdlib search path. No PYTHONPATH or ambient site startup is used. Cases:
semantic ID rewrite (exit 0), valid metadata mismatch (exit 1),
contradictory link (exit 2), default picture-only mode refusal (exit 2),
and an owned symlink input refusal (exit 2). It verifies the complete
typed report including wrapper-label comparison, fixed refusal text,
absence of private labels and paths, unchanged fixture bytes and bounded
outputs; the temporary directory is removed. Pure fixture/command/evidence
tests pass. The actual CLI subprocess witness is not asserted to have run
until the explicit command returns its verified result.
