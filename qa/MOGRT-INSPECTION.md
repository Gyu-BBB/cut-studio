# PST-05 부분: Adobe MOGRT 선언 읽기

타임라인의 **MOGRT 검사**는 명시적으로 선택한 템플릿에서 읽기 전용
리포트를 보여 줍니다. 검사 자체는 프로젝트에 레이어를 추가하거나
프리셋을 설치하지 않습니다. Adobe 실행, 템플릿 렌더 및 변환, 글꼴 검색/활성화, 외부 링크
접근은 하지 않습니다. 신고된 의존성은 함께 보여주지만, 설치 여부나
실제 필요한 파일명은 확인하지 않습니다.

지원 파일 계열은 Adobe After Effects의 확인된 API 1.5 또는 1.7 선언이 있는 16 MiB 이하
ZIP형 MOGRT에 한합니다. 최상위 definition.json(128 KiB 이하)만 메모리로
읽으며 project.aegraphic 및 미리보기는 열지 않습니다. 멤버 수와 선언된
비압축 총량(64 MiB)에 상한이 있으며 알 수 없는 구조·버전은 거절합니다.
소스 텍스트 기본값, 숫자 슬라이더 값·범위, 확인된 1.7 RGBA 색상 선언을 보여 줍니다. 이름이
Color Choice인 값도 실제로 숫자 슬라이더라면 색상이 아닌 슬라이더로
표시합니다. 미지원 타입은 이름·타입만 남기며 값을 해석하지 않습니다.
Adobe의 공개 튜토리얼은 동작의 근거이고, 아래 고정 표본의 선언 형태가
좁은 읽기 범위의 근거입니다. 이 파일 형식 전체의 API 계약은 아닙니다.

[Adobe의 MOGRT 공식 튜토리얼](https://helpx.adobe.com/premiere/desktop/add-text-images/insert-images-and-graphics/working-with-these-motion-graphics-templates-in-premiere.html)
페이지가 내려받도록 제공하는 **example projects** ZIP 안의 두 파일을
개별 SHA-256으로 고정해 확인했습니다. 원본 ZIP·템플릿은 저장소에 넣지
않았습니다. 테스트는 해당 원본 바이트를 선택하는 데만 쓰이며 템플릿을
Adobe나 다른 프로그램에서 열거나 설치하지 않았습니다.

| Adobe 튜토리얼 표본 | 실제로 확인한 선언 | SHA-256 |
|---|---|---|
| Sports Title | 소스 텍스트 3개, Color Choice 숫자 슬라이더, SolProMedium-Italic, Box Blur 선언 | 1d4b21c2b84797d086783335b2d1b3711dd21446958a2c8d59150c46559094a0 |
| Sports Lower Third (CSV) | 숫자 슬라이더, 미지원 Spreadsheet 타입 11, .ai 및 .csv 선언 | e943883fcf6512208d9f0f98569e3dc9a351d854bd783667751993a45800b7b8 |

```sh
PYTHONPATH=.:qa python3 -B -m unittest qa.test_mogrt_inspect
CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
  CUT_STUDIO_ADOBE_MOGRT_TUTORIAL=/path/to/adobe-tutorial.zip \
  node qa/test_mogrt_inspect_browser.cjs
```

튜토리얼을 생략하면 자체 제작 합성 선언으로 같은 경로를 검사할 수
있습니다. Mac Chrome 검증에서 로컬 검사 API 이외의 요청이 없었고,
미디어·프로젝트·출력 파일 바이트가 바뀌지 않았습니다. 아래 버튼으로
새 제목을 만들 수 있지만 MOGRT 자체의 편집 및 렌더는 지원하지 않습니다.


## Source Text → plain editable title
[Adobe's Essential Graphics documentation](https://helpx.adobe.com/after-effects/desktop/motion-graphics/work-with-motion-graphics-templates/creating-motion-graphics-templates.html)
identifies Source Text as a property exposed by a template, distinct from
font and styling controls. The pinned Adobe tutorial verifies the narrow
type-6/localized-string mapping. **Add as plain title** uses one explicitly
selected default Source Text string to create a plain, editable, three-second
Cut Studio title at the captured playhead. It uses a local default font and
white text. It does not identify or recreate the original template layout,
fonts, text style, color, timing, expressions, media or controls. Numeric
Color Choice remains a slider in inspection, not a title color.

No changes are made before this action; only regular Cut Studio clip/project
state changes on insertion/save. Single empty eligible tracks may be reused;
otherwise an available new track is added without overwriting another clip.
Limits follow the native title editor: nonblank, at most 240 UTF-16 code
units and 16 lines, no disallowed control characters. Plain line breaks are
normalized to LF. Excess text remains inspectable and is not silently cut.

Actual isolated Mac Chrome with the pinned Sports Title opened three text
declarations, inserted one as a single native text clip without adding media,
saved and reopened the exact declared text, edited it normally, and rendered
the actual changed title to a transparent PNG. The pinned CSV template
offered no native title action. No Adobe host or package payload was run.

## API 1.7 declared color → optional swatch for a plain title

Adobe’s [replaceable media tutorial](https://helpx.adobe.com/after-effects/desktop/motion-graphics/work-with-motion-graphics-templates/replace-media-motion-graphics-templates.html)
explicitly provides the [Miami Moon Intro sample ZIP](https://helpx.adobe.com/content/dam/help/en/after-effects/using/replace-media-motion-graphics-templates/jcr_content/main-pars/download_section/download-1/miami_moon_intromogrt.zip). The nested
MOGRT artifact (not checked in) has SHA-256
`1f399106d1d2e4b7c0c62e2949879b2cec80cfa7dd46b3b759412b0d830d98e8`.
The AE 1.7 manifest type-4 Title Color has four finite normalized
components; their exact declared values are retained for inspection.
Eight-bit swatches use nearest byte rounding and do not infer the original
After Effects composition or monitor ICC profile. A new Cut Studio plain
title defaults to white. The user may explicitly choose any declared
opaque swatch; numeric sliders, translucent swatches and replaceable-media
fields never become implicit title colors. The control's authored link to
its original AE layer is not restored.

The exact chosen color from the official sample is `#e5b5cd`. In isolated
Mac Chrome, selecting that swatch and the template's Source Text made one
ordinary editable title without copying template media. After native
save/reopen and an independent text edit, every opaque decoded PNG glyph
pixel is [229,181,205,255]. Cancellation/inspection does not change any
project, media or output files. No AE/Premiere rendering, layout/effects or
dependency execution. The route still reads only the original bounded
definition.json member and does not open project.aegraphic or thumbnails.

Run the official sample regression with
`CUT_STUDIO_ADOBE_MOGRT_COLOR=/path/to/miami_moon_intromogrt.zip
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mogrt_color_browser.cjs`.

## Exact staged MCP declaration assessment (PST-05 partial)

A private owner-staged synthetic or otherwise authorized tiny archive (16 KiB
maximum) at `mcp-media-import/<32-hex-token>.mogrt` can be assessed using
`--approve-mogrt-declarations TOKEN SHA256` and the single
`get_approved_mogrt_declarations(approval_id)` tool. It calls the existing native
definition-only parser and reports declaration counts, plain-title eligibility,
selectable opaque swatch count, and counts of unsupported controls and declared
dependencies. Text, labels, fonts, values, media paths, and archive contents are
not returned. No extraction, AE-project opening, code execution, dependency
installation, project mutation, or Adobe-host rendering occurs. Exact digest and
private ordinary-file checks are mandatory.

A native Mac Chrome synthetic test compares the real picker's title and swatch
option counts with the official SDK assessment, then manually chooses the swatch,
creates a native title, saves/reopens, edits its text, and decodes the native PNG.
The MCP operation itself does not create a title: native title creation currently
chooses the first installed browser font and available visual track at the
current live playhead, not a shared saved-project planner with an approved font,
placement and revision. Arbitrary template names or text are never taken from
the assessment tool output as edit instructions. Adobe MOGRT editing/rendering
and general MCP creation of a native title from a template remain unverified.

```sh
PYTHONPATH=.:qa python -B -m unittest qa.test_mcp_mogrt_declarations qa.test_mogrt_inspect
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=/path/to/mcp/python \
  node qa/test_mcp_mogrt_declarations_browser.cjs
```

## Explicit multi-Source Text → consecutive native title sequence (PST-05 partial)

The existing per-row **Add as plain title** action remains unchanged.
For a definition with at least two eligible Source Text declarations,
the native inspection dialog now also offers checkboxes and **Add
selected texts as title sequence**. Explicitly choose 2–8 distinct
texts (not sliders, other control types, or media). The new native
clips use declaration order, a user-visible fixed 3-second duration
per title, and the captured playhead. The user may manually choose
one of the declared opaque swatches for all selected titles or leave
the default white. This is a native editorial sequence, **not** the
original After Effects composition, keyframes, timing, style, layout,
font, expression, or control association. Only the already inspected
text and explicitly chosen color are used; no archive payload or
dependency is opened, installed, or executed.

A data-only planner checks selected text validity (UTF-16 and line
limits, LF normalization, disallowed controls and unpaired surrogates),
known type, unique selection, exact normalized opaque swatch, native
frame grid, project ID/revision/FPS/captured playhead, 180-clip and
16-track limits, and the full consecutive interval. It may reuse a
single visible, unlocked ordinary visual track that is free throughout
the interval, excluding caption, matte and structured PSD tracks;
otherwise it creates one new visual track if capacity allows. The
editor prepares all exact clips and the optional track before a single
native mutation/undo transaction. A stale project, changed playhead,
overlap without another available track, invalid value or exhausted
capacity therefore refuses the entire batch, never a partial batch.
No media asset or template engine is involved. The MCP declaration
assessment remains read-only and unchanged.

Pure source-level planner checks include declaration order despite
selection order, multiple languages/LF/emoji and exact title starts,
opaque swatch/default white, invalid/duplicate/unsupported controls,
capacity, stale context and frame-grid boundaries, and reuse/new-track
fit with locked, occupied, matte, caption and structured track handling.
The actual browser/file-picker/edit/save/reopen/undo acceptance was not
run in this source-only change; one transaction is the implemented
editor structure, not yet a browser-proven claim. No Adobe host or
full MOGRT support is implied.

    node --test qa/test_mogrt_sequence_plan.cjs

## Exact declared locale → native title (opt-in)

The default inspection keeps its existing English (en_US) or first
declared fallback, including the existing MCP count-only projection.
For multilingual templates select **Select declared Source Text locales**
before choosing the file. A separate loopback read-only route
/api/exchange/mogrt/inspect-localized returns only the already known
type-6 Source Text strDB locale keys and literal strings in declaration
order. Unsupported control values, AE project and thumbnails are never
read or exposed by this route. No text translation, language inference,
font installation or authored timing/layout is supplied.

Choose an exact locale for each exposed text. No title is enabled before
that explicit choice, nor for absent/ambiguous language keys or strings
outside the native title constraints. Each selected literal can become
one ordinary native title or participate in the existing explicit
2–8-title sequence. Missing locales do not fall back to another language
in opt-in mode. LF normalization, explicit opaque swatch, existing
native font/geometry and atomic sequence transaction rules remain.
Changing the opt-in resets the report and requires selecting the file
again. Default inspection and MCP do not return the locale variants.

Independent synthetic Korean, English, French and Japanese declarations
exercise the parser and actual pure sequence planner, including
unsupported controls and unreadable opaque archive members. No browser,
Adobe host, template execution, SDK or actual render claims.

### Guarded localized native data acceptance candidate

    CUT_STUDIO_QA_GUARDED_MOGRT_LOCALIZED_HTTP=1 PYTHONPATH=.:qa \
      /opt/homebrew/bin/python3 -B -m qa.guarded_mogrt_localized_http

Run only in an approved quiet disposable worktree. The existing exact
kernel loopback, idle, CPU/RSS, disk, fixture and process cleanup guard is
unchanged. The independently generated archive has multilingual Source
Text variants, an unselected text, unsupported media declaration, inert
AE payload with corrupt CRC and one opaque swatch. Both ordinary and
localized routes must be read-only, with the ordinary report exactly
equal after removing the opt-in locale additions. A plain Node data-only
witness calls the actual native locale selection helper and native
sequence planner before native persistence. Explicit Korean and French
locales (not the defaults) become two exact three-second native title
clips with LF-normalized text, declaration order and chosen color.
Ordinary and portrait 4K project graphs save/reopen, existing clip and
unrelated project stay unchanged. Missing, unselected, case-mismatched
and unsupported control choices, stale playhead and unavailable tracks
are refused. Malformed ZIP, duplicate locale and wrong content type
refuse with zero changes or media/export files. No actual guarded run,
browser UI, undo/redo, Adobe host, renderer or MCP execution claimed by
this source-only candidate.

### Shared native placement and dialog-session validity

Single-title insertion now uses the same planner as the existing sequence
route for exact project ID, revision, FPS and captured playhead, frame
bounds, clip/track capacity, and unmuted/unlocked ordinary visual track
selection. Caption, matte-source and structured PSD lanes are excluded.
Both operations prepare and compare the entire normalized title plan
before one editor/undo transaction. Default locale selection, explicit
localized text selection and sequence declaration order are unchanged.

Opening a dialog creates a fresh immutable captured context and invalidates
an older request. Close intent and cancel invalidate synchronously; the
response and all generated actions must match the current open token and
request, even if an aborted response still resolves. A delayed close event
from the previous opening cannot invalidate a newer active session.

Pure Node tests execute the actual mounted editor callbacks with mocked
project state and actual dialog handlers with mocked DOM/fetch. They
verify stale single and sequence rejection, unsuitable destination
exclusion, full-capacity and normalization refusal, close/reopen with
a delayed stale response or action, cancellation and immutable context.
This is callback/plan evidence, not an actual browser session or new
HTTP, rendered output, or Adobe-host evidence.

    node --test qa/test_mogrt_stale_callbacks.cjs qa/test_mogrt_sequence_plan.cjs qa/test_mogrt_localized_plan.cjs


## Explicit native title drafts from inspected Source Text

The existing plain-title and three-second declaration sequence actions are
unchanged. In the same inspector, explicitly select 1–8 eligible Source Text
controls for a **new native title draft**. Each selected control may be
independently edited before insertion: text (including line breaks), integer
font size 16–240 px, opaque RGB color and integer duration 1–30 seconds.
These are user-created native values, not recovered template defaults. An
exact locale must first be selected if localized inspection is enabled.
Changing an input clears explicit consent. The warning and consent describe
the loss of original font, position, layout, animation and effects in both
Korean and English. The input archive is never altered, installed or run.

The native planner verifies eligible source declarations, unique selection,
native values, exact captured project context, entire combined interval,
track and clip capacities. The existing editor transaction validates all
normalized native clips before applying one undoable mutation. New clips
are ordinary editable titles in declaration order, use the existing
available native font, and carry only user-selected data. No unsupported
authored controls, AE template execution, Adobe compatibility, MCP or
browser/renderer acceptance is implied. Pure planner and mocked editor/
dialog callbacks check explicit consent, stale and invalid refusal, LF,
declaration order, native settings and serialized title fields.

    node --test qa/test_mogrt_sequence_plan.cjs qa/test_mogrt_stale_callbacks.cjs qa/test_mogrt_localized_plan.cjs
