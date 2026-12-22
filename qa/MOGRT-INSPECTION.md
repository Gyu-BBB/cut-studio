# PST-05 부분: Adobe MOGRT 선언 읽기

타임라인의 **MOGRT 검사**는 명시적으로 선택한 템플릿에서 읽기 전용
리포트를 보여 줍니다. 검사 자체는 프로젝트에 레이어를 추가하거나
프리셋을 설치하지 않습니다. Adobe 실행, 템플릿 렌더 및 변환, 글꼴 검색/활성화, 외부 링크
접근은 하지 않습니다. 신고된 의존성은 함께 보여주지만, 설치 여부나
실제 필요한 파일명은 확인하지 않습니다.

지원 파일 계열은 Adobe After Effects의 API 1.5 선언이 있는 16 MiB 이하
ZIP형 MOGRT에 한합니다. 최상위 definition.json(128 KiB 이하)만 메모리로
읽으며 project.aegraphic 및 미리보기는 열지 않습니다. 멤버 수와 선언된
비압축 총량(64 MiB)에 상한이 있으며 알 수 없는 구조·버전은 거절합니다.
알려진 소스 텍스트 기본값과 숫자 슬라이더 값·범위만 보여 줍니다. 이름이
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
