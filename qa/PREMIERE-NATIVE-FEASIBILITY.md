# XCH-04: Premiere 네이티브 .prproj 지원 가능성

**판정: 미구현.** 지원이 문서화된 독립 파일 리더/라이터 계약과
Premiere가 설치된 테스트 환경을 확인하지 못했습니다. 아래의 헤더 확인을
프로젝트 가져오기, 편집 가능한 데이터 복구, 또는 왕복 성공으로 세지 않습니다.
XCH-15의 역방향 저장도 별도 미검증입니다.

## 확인한 공개 자료

- Adobe의 [Premiere 프로젝트 UXP 레퍼런스](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/project)는
  `Project.open`과 `project.saveAs`를 설명합니다. 이것은
  [Premiere 호스트의 도구 API](https://developer.adobe.com/premiere/uxp/ppro-reference/)이며,
  Cut Studio에서 동일한 파일을 직접 열고 쓰는 파일 형식 명세가 아닙니다.
- Adobe의 [25.6.0 호환 문제 안내](https://helpx.adobe.com/premiere/desktop/troubleshooting/limitations-and-known-issues/cannot-open-25-6-projects-in-25-x.html)는
  파일 형식 변경으로 같은 25.x 계열끼리도 문제가 생긴 경우를 기록합니다.
  Adobe의 [이전 버전 호환 일반 안내](https://helpx.adobe.com/ca/premiere/desktop/organize-media/create-projects/backward-compatibility-of-projects.html)는
  이전 버전 작업을 위해 XML 교환을 안내합니다. 기존 Cut Studio XML
  경로는 자체적으로 검증한 컷 범위만 지원하며, 이것을 Adobe 앱
  왕복 완료로 해석하지 않습니다.

## 제공된 프로젝트 2개의 헤더 관찰 (메타데이터 한정)

| 출처 | 원본 길이 | SHA-256 | 관찰된 마커 |
|---|---:|---|---|
| Adobe [공식 템플릿 튜토리얼](https://helpx.adobe.com/premiere/desktop/organize-media/create-projects/create-your-own-project-templates.html)의 다운로드 ZIP 내부 Template project.prproj | 84,492 B | 1c5589eb9ac04c7f3e8cbc8197a6391ad86efe43fd4213aa050831f18be1a525 | gzip, PremiereData 3, Project 37 |
| CC0 [test.prproj](https://github.com/sergeiventurinov/PRPROJ-READER/blob/a51a2a5b1095b8bdead114c812e85132a5eb26e0/test.prproj) / [고정 라이선스](https://github.com/sergeiventurinov/PRPROJ-READER/blob/a51a2a5b1095b8bdead114c812e85132a5eb26e0/LICENSE) | 38,177 B | 1ef53506bc881ca5df3e73e75abc7e7a1aa949183148071e7017a99a98d26687 | gzip, PremiereData 3, Project 38 |

통상 gzip 표시와 해제한 선두 최대 1 KiB에서 루트 및 Project의 숫자
표시만 확인했습니다. 숫자는 파일에서 관찰한 값이며 제품 버전이나 지원
등급으로 해석할 근거가 아닙니다. 두 표본의 내용, 외부 미디어 연결,
프로젝트 그래프, 스크립트는 열지 않았고 원본 파일도 저장소에 넣지
않았습니다. 대상 맥의 표준 앱 설치 위치에서 Premiere를 발견하지
못했고 앱 실행/설치, 계정 연결, 호환성 테스트를 하지 않았습니다.

## 재개 조건

1. 명확히 허가된 Premiere 호스트와 고정된 두 제품 빌드, 각각에서 생성하고
   다시 여는 데 문제가 없는 테스트 프로젝트 및 로컬 테스트 미디어.
2. 원본마다 시퀀스 타임베이스, 소스와 레코드 인·아웃, A/V 트랙,
   링크 상태, 마커, 효과·전환 등 보존 필드와 허용되지 않는 손실 목록.
   어도비가 제공하는 프로젝트 API 또는 문서화된 교환 표면에서 이 값을
   독립적으로 확인할 수 있어야 합니다.
3. 프로젝트 원본을 수정하지 않는 시험 복사본으로 두 버전에서
   열기→편집→별도 저장→다시 열기, 위 보존 필드와 실제 프레임·오디오
   비교. 잘못된 버전 및 손실 항목은 묵시적으로 가져오지 않고 알립니다.

호스트 확보 전에는 두 헤더에서 읽은 값으로 가져오기 메뉴, 독립 파서 또는
라이터를 추가하지 않습니다.


## Native project boundary versus the documented XML path
The two existing pinned native-project samples prove only a versioned
PremiereData envelope. Adobe's [Project](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/project)
and [VideoClipTrackItem](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/videocliptrackitem)
references define the host API's project and timing semantics, not those
fields' representation inside a standalone project file. Even Adobe Media
Encoder's documented native sequence access runs in a proprietary host.
Without authorized host output pairing actual timeline frame offsets and
source trims to both samples, do not infer a native project parser from
these headers. Adobe's [FCP 7 XML export](https://helpx.adobe.com/premiere/desktop/render-and-export/export-files/export-a-project-as-a-final-cut-pro-xml-file.html)
is a separate documented handoff, and the bounded Cut Studio xmeml subset now
retains named sequence point markers on that route. It does not open .prproj.

## Subsequent bounded read-only inventory (still not native exchange)

Adobe's [staff response](https://community.adobe.com/questions-729/could-i-decompress-it-using-a-sdk-fuction-1368369)
specifically advises using Premiere APIs rather than parsing native files.
The UXP host is still unavailable. As a separately scoped diagnostic, this
revision inspects only the ordinary A/V *membership* graph, not a timeline
import or serialization contract.

Reference evidence: MIT-licensed [format notes](https://github.com/catastrofia/prproj-parser/tree/22bdecd3894b8051850ece45805e15a197bf36a5/docs/prproj-format)
at commit `22bdecd3894b8051850ece45805e15a197bf36a5` describe observed
UTF-8/GZIP PremiereData 3 and top-level ID/UID definitions, Project pointer,
Sequence/TrackGroup/Track/TrackItem membership. Their actual project corpus
is private and their public fixtures are synthetic. The separate
[py-premiere](https://github.com/pouf/py-premiere/tree/726283686ea1ffe6c91ab748bba9f26a1b30b8aa)
repository lists project files as Git LFS pointers; no LFS binary was
obtained. The inventory implementation is independently written, without
vendoring or executing the third-party parsers.

The earlier pinned CC0 sample above was checked anew. Exact license file
SHA256 `a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499`;
project bytes SHA and size match the original witness above. Decompressed
length is 765,323 bytes. The observed graph contains 1 sequence, 2 video
tracks, 4 audio tracks, 2 video items, 1 audio item, and 3 top-level Media
objects. The local inventory parser and actual official MCP SDK returned
these same counts. The source bytes were held in a temporary private
operator fixture, removed afterward, not committed or published. No media
was fetched, opened or resolved and no filenames, paths, titles, IDs or
personal information were output. No Adobe app was installed, opened or
tested, and no native project was imported into the editor.

The opt-in `--approve-premiere-native-inventory STAGED_TOKEN SOURCE_SHA256`
MCP mode exposes only `get_approved_premiere_native_inventory` in addition
to default read-only tools. The private staged file must be
`mcp-media-import/TOKEN.prproj`, exact SHA-256, regular singly-linked owner
file with no group/other access. Returned fields are fixed counts,
compression, numeric revision, and negative capability flags. UTF-8 plain
or one gzip stream only, max 2 MiB source, max 8 MiB expansion, 100k XML
nodes, depth 64, 10k direct children. DTD/entity/processing-instruction
declarations, unknown project/root versions, duplicate top-level definitions,
ambiguous/missing/duplicate ordinary track membership, nonempty DataTrackGroup
and orphan ordinary A/V objects refuse with generic error. Accepted revision
38 is from the verified CC0 sample; revisions 40,42,43,45 are observed in
the pinned reference notes, not independently host-verified. The newer
synthetic fixture validates only this documented membership shape.

This read-only inventory **does not** validate clip timing, source assignments,
effects, caption/data tracks, media, actual rendered parity, importability,
host compatibility or any native writer. XCH-04 direct exchange and XCH-15
native reverse save remain incomplete, without an Adobe host; the inventory
does not alter any project or the basic-function completion count.

## Optional separately approved declared timing projection

This scope is more informative than the inventory, and therefore uses a
separate exact staged approval `--approve-premiere-native-timing STAGED_TOKEN
SOURCE_SHA256` / `get_approved_premiere_native_timing`; the prior
counts-only mode is unchanged. It returns only numeric sequence/track/item
ordinals, declared source and timeline ticks as decimal strings, exact
sequence rational frame rate, audio sample rate, and anonymous unresolved
media-object ordinals. It never returns source paths, names, IDs or project
contents and never opens referenced media. Source offsets are not normalized
to file time; effects and host/render parity are explicitly unverified.

Evidence for the clock and field semantics:
- Adobe's [XMP Dynamic Media](https://developer.adobe.com/xmp/docs/xmp-namespaces/xmp-data-types/)
  reference identifies DVATicks as the 254,016,000,000/s clock. Adobe's
  host [VideoClipTrackItem](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/videocliptrackitem)
  and [AudioClipTrackItem](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/audiocliptrackitem)
  APIs distinguish timeline start/end from project-item in/out.
  These public host API contracts are not claims about native on-disk layout.
- The exact pinned MIT [field notes](https://github.com/catastrofia/prproj-parser/blob/22bdecd3894b8051850ece45805e15a197bf36a5/docs/prproj-format/06-timing.md)
  and [reference traversal](https://github.com/catastrofia/prproj-parser/blob/22bdecd3894b8051850ece45805e15a197bf36a5/docs/prproj-format/05-traversal.md)
  document the corresponding observed raw graph fields. The previously
  verified 38,177-byte CC0 sample independently contains the same timing and
  reference chain; its group index 0 actually refers to audio and 1 to video,
  so group meaning is established by resolved type, never guessed by index.
- Actual pinned CC0 witness: video rate 8475667200 ticks/frame
  (30000/1001 fps), audio rate 5760000 ticks/sample (44,100 Hz). Its two
  video items are **adjustment layers**, not verified media footage, both
  frame 149–298 with declared source ticks 914456685542400–915719559955200.
  The ordinary audio item is frame 149–2596, ticks
  1262874412800–22002832051200; source ticks 0–20739957638400,
  unresolved media-object ordinal 3. These endpoints are not on the
  44.1-kHz sequence audio sample grid. No sample rounding or physical
  source offset assumptions were made. All actual counts and timing fields
  were independently asserted through the official MCP SDK against the
  exact pinned sample; temporary bytes were removed, no media was opened.
- Synthetic project revision 45 uses the documented version-4 TrackItem
  missing-zero-Start convention. Modern actual host projects were not
  available and no modern roundtrip or arbitrary source semantics are claimed.

The bounded route is restricted to the known PremiereData graph and
explicitly enumerated ordinary A/V track membership, up to 8 sequences,
64 tracks, 256 items. It supports only enumerated video and audio rates,
valid tick integers, exact equal declared source/timeline duration with no
non-unit declared playback speed, no observed reverse/remap/transition
markers, no overlap within one track, and video timeline endpoints aligned
to the sequence frame clock. Audio endpoints are maintained as raw ticks,
with a separate grid indicator (frame ordinal is null if off the video
clock). Ambiguous/missing index or reference hops, unsupported/unknown
source type including nested sequences, malformed ticks or data/caption
tracks are refused by generic error. Adjustment layers explicitly need
recreation, and all other resolved internal Media objects are still
unmapped and unverified externally. Neither file-media relative source
start nor actual effects are inferred from this graph.

This is a read-only declared cut-plan aid, **not** native file import,
source assignment, actual editing, effect reconstruction, native write,
or Premiere host acceptance. XCH-04 and XCH-15 core requirements remain
incomplete and the basic feature count is unchanged.

## Strict declared source-clock reconciliation preview (synthetic subset)

The earlier independently verified CC0 project cannot establish direct
ordinary video relinking: its two video items are adjustment layers, and the
ordinary audio item is off the declared sequence audio sample grid. Adobe's
host APIs and the pinned MIT format notes above do not establish that an
arbitrary on-disk source InPoint equals file-relative time or that omitted
native effect/track declarations are benign. XCH-04 native .prproj import
remains **missing**, and XCH-15 is unchanged. No additional project download,
media read, Adobe host execution or native compatibility inference was made.

The read-only readiness API POST /api/exchange/premiere-declared-clock/preview
accepts JSON with exactly profile (cut-studio-premiere-declared-clock-plan-v1),
projectBase64 (canonical base64 of explicit bounded .prproj bytes),
projectSha256 (exact source bytes), and sourceClocks (array of anonymous
operator declarations). Each declaration has exactly mediaObjectOrdinal,
originTicks (decimal string of the operator-declared absolute source time
origin), frameCount, rateNumerator, and rateDenominator (1). No media ID,
path, filename, source lookup, project or write is accepted. The only possible
output is a redacted read-only arithmetic timing plan and exact binding digest.

The strict whitelist accepts only the known minimal synthetic documented
PremiereData 3 graph, revision 38 or 45, one picture sequence, one video track,
24/25/30/50/60 fps, up to 64 ordered nonoverlapping ordinary cuts and 8
anonymous media objects. Each node and attribute, child multiplicity and
reference hop is checked; orphan graph objects, unknown nested fields,
unsupported revisions/topology, adjustment, effects, transitions, remap,
non-unit playback, audio/captions/data tracks and ambiguous references refuse.
Declared FilePath text is bounded inert metadata only, never dereferenced,
matched, normalized, returned or used as a basename. The existing UTF-8/single
gzip envelope/depth/count/expansion limits are unchanged. This strict shape is
not established as a real Premiere-authored file profile; richer files refuse.

Source-origin and capacity declarations are operator assertions, not verified
source properties. For every cut the planner subtracts the declared origin
from both raw source ticks, requires exact nonnegative half-open relative
frame endpoints on the same integer-rate clock, equality to the sequence
duration and bounded source capacity (max 10,800 frames). No rounding,
guessing, path matching or silent omission. Gaps and shared anonymous media
ordinals are preserved. The plan digest binds source bytes, all declarations
and the derived cuts. No source identity/actual frame clock, effects, host,
canvas geometry, real media, editable timeline or project mutation is
certified. The endpoint does not create a native manifest or apply the plan.

Pure independent synthetic tests cover revision 38/45, plain/gzip, two
nonzero and differently aligned declared origins, three cuts including a gap
and repeated media reference, exact frame intervals, changed origin digest,
unknown fields/effects/orphans/topology/clock/version, capacity/ordinal/path
refusal, malformed/gzip expansion/concatenation/DTD, and no private metadata
returned. This source-only partial readiness feature is not an actual
Premiere or HTTP acceptance result. No completion-count promotion.

The strict readiness profile also binds every repeated MasterClip reference
consistently to the same declared VideoMediaSource and Media object. Closed
membership alone is insufficient: two cuts may otherwise refer to one master
through inconsistent sources without creating an orphan. Such ambiguity,
including distinct source objects that point to the same Media, is refused;
valid repeated reference to the same exact pair is retained. A separate pure
synthetic test holds every object reachable while injecting both inconsistent
associations. This rule describes the strict readiness subset, not verified
Adobe host master-clip semantics.
