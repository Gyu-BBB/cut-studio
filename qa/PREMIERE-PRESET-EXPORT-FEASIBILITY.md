# PST-04: Premiere 효과 프리셋 내보내기 범위

**판정: 미구현.** Cut Studio의 효과 프리셋 저장은 자사
`.cutpreset.json`만 생성합니다. Adobe `.prfpset` 쓰기·적용,
Adobe `.epr` 변환, Premiere 앱의 재가져오기·프레임 동등성은 검증하지
않았습니다. 이 작업은 UI에 파일 포맷을 명시하고 잘못 선택한
`.prfpset`을 서버 요청이나 프로젝트 수정 전에 안내합니다.

## Premiere의 지원되는 작업과 API

- [Adobe의 효과 프리셋 작성 문서](https://helpx.adobe.com/sg/premiere/desktop/add-video-effects/apply-video-effects/create-effect-presets.html):
  Premiere의 Effect Controls에서 실제 효과의 설정 및 키프레임을
  프리셋으로 저장할 수 있습니다. Scale은 대상 길이에 비례하도록
  키를 옮깁니다. In/Out 앵커는 각 클립 경계와 효과 키 사이의
  상대적인 시각을 유지하는 방식입니다. 이 설명은 사용자 화면 동작의
  계약이지 `.prfpset` 내부 형식이나 원시 타이밍 코드 표가 아닙니다.
- Adobe의 [키프레임 효과 예제](https://helpx.adobe.com/ph_fil/premiere-pro/how-to/ken-burns-effect.html)는
  모션 효과를 저장한 뒤 효과 프리셋 우클릭 메뉴에서 가져오기와
  내보내기를 안내합니다. [효과 적용 문서](https://helpx.adobe.com/uk/premiere/desktop/add-video-effects/apply-video-effects/apply-effect-presets.html)와
  [모션 프리셋 예제](https://helpx.adobe.com/sk/premiere-pro/how-to/create-animation-presets.html)를
  보면 효과 종류에 따라 적용·병합에서 추가 조건이 있습니다.
- 공식 Premiere UXP의 [ComponentParam](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/componentparam),
  [Keyframe](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/keyframe)은
  실제 Premiere 프로젝트의 매개변수, 값, 시간, 보간을 다루는 API를
  공개합니다. 확인한 [Exporter](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/exporter),
  [EncoderManager](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/encodermanager)와
  공식 UXP 참고 자료에서는 편집 효과 프리셋을 `.prfpset`으로 생성하는
  문서화된 메서드나 독립 파일 작성 계약을 찾지 못했습니다. 이것은
  Premiere 안에서 수동으로 작성한다는 공식 흐름이 불가능하다는 뜻은
  아닙니다. [Preset Manager](https://helpx.adobe.com/uk/premiere/desktop/render-and-export/export-files/preset-manager-overview.html)의
  출력 프리셋과 [Media Encoder의 .epr](https://developer.adobe.com/media-encoder/uxp/media-encoder-api/preset-manager/preset/)은
  인코딩 설정으로, 편집 효과 프리셋을 대신하지 않습니다.

## 실제 왕복 시험의 승격 조건

1. 사용자 허가된 고정 Premiere 빌드에서 일반 영상과 하나의 내장
   모션 효과만 사용합니다. 대상 Premiere의 효과·매개변수를 API 또는
   UI로 확인한 후, 파일은 공식 Effects 메뉴에서 생성합니다.
2. 원본과 길이가 다른 대상 클립에서 Scale·In·Out을 각각 재적용한
   참조를 저장합니다. 정해진 FPS에서 첫·중간·끝 키 위치, 키 값과
   보간, 효과 순서 및 기본 적용 상태를 비교합니다. In/Out 트림이
   있는 클립 및 기존 Motion 키가 있는 대상은 별도 조건입니다.
3. 지원한다고 명시할 고정 조합은 Premiere에서 생성한 참조와 다시
   가져온 파일의 값 및 기준 프레임이 독립 비교를 통과한 경우에만
   추가합니다. LUT/외부 효과 등 포함하지 않는 구조는 묵시적으로
   삭제하지 않습니다. 파일 확인만 됐거나 Premiere가 열기만 했다는
   결과는 동등성으로 세지 않습니다.

## 이 버전의 실제 검증

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_preset_format_boundary_browser.cjs
```

Mac Chrome에서 한국어와 영어의 자사 포맷 표시, 실제 다운로드 파일
이름·v1 JSON 스키마 및 네이티브 posterize 값을 확인했습니다. Adobe
확장자를 가진 무해한 표시용 샘플을 자사 가져오기로 잘못 선택하자
PRFPSET 검사 도구를 안내했고 추가 요청이나 프로젝트 변경이 없었습니다.
프리셋 내용 적용은 [자사 FX-04 검증](NAMED-EFFECT-PRESETS.md)의 별도
범위입니다. Adobe를 실행·설치하지 않았습니다.
