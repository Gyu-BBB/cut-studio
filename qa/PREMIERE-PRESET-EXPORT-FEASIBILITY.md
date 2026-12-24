# PST-04: Premiere 효과 프리셋 내보내기 범위

**판정: 미구현.** Cut Studio 독립 실행기의 효과 프리셋 저장은 자사
`.cutpreset.json`만 생성합니다. Adobe `.prfpset` 독립 생성·적용,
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
  기존 공식 UXP 참고 자료에서는 편집 효과 프리셋 생성 메서드를
  찾지 못했으나 2026-12-24 재확인한 27.1 호스트 API에는 생성 메서드가
  공개됐습니다(아래 참조). 독립 파일 작성 계약은 여전히 확인하지 못했습니다. [Preset Manager](https://helpx.adobe.com/uk/premiere/desktop/render-and-export/export-files/preset-manager-overview.html)의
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


## 2026-12-24: 공식 27.1 호스트 생성 API 재확인 및 소스 전용 준비

Adobe가 제공하는 [Premiere UXP 타입 선언](https://github.com/adobe/premierepro-types/blob/main/src/premierepro.d.ts)에서 `EffectPresets.createFile(trackItem, components, options)`와 `Constants.EffectPresetTimingMode`가 확인됩니다. [AdobeDocs 공식 효과 API 예시](https://github.com/AdobeDocs/uxp-premiere-pro-samples/blob/main/sample-panels/premiere-api/src/effects.ts)의 `createPreset`은 27.1 이상에서 실제 선택 클립의 효과를 전달하는 방법과 Opacity의 정확한 match name `AE.ADBE Opacity`를 보여줍니다. 호스트는 실제 효과 값으로 파일을 생성하며 공식 계약상 기존 파일을 덮어쓰지 않습니다. 이 호스트 호출 계약은 독립 XML 직렬화 규격, 저장 값 단위, 원시 Type 숫자 또는 Cut Studio 효과 매핑을 공개하는 것이 아닙니다. PST-03 읽기 전용 파서의 판정을 승격하지 않습니다.

`native/premiere-preset-host-export/`에는 해당 호스트 API를 이용할 독립적 **소스 전용** 준비 패널을 추가했습니다. 설치·패키징·호스트 실행은 하지 않았습니다.

- 매니페스트, [UXP host.version](https://developer.adobe.com/premiere/uxp/uxp-api/reference-js/modules/uxp/host-information/host) 및 런타임 API 유무를 모두 확인합니다. 27.1 미만, 확인 불가 버전, 메서드나 SCALE enum 부재는 거부합니다.
- 활성 시퀀스에서 사용자가 직접 선택한 일반 영상 클립 하나만 검사합니다. [TrackItemSelection](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/trackitemselection), [VideoClipTrackItem](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/videocliptrackitem), [Component](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/component), [ComponentParam](https://developer.adobe.com/premiere/uxp/ppro-reference/classes/componentparam)의 계약을 사용합니다. 비활성·조정 레이어·오프라인·중첩·멀티캠·병합·변속, 정확한 이름의 Opacity가 없거나 여러 개인 클립은 거부합니다. 이미 설정한 정적 Opacity의 기존 스칼라 매개변수만 상태 재확인에 사용합니다. 애니메이션 키·복합 값은 거부하며 다른 효과는 매개변수를 읽거나 함께 내보내지 않습니다. 개수만 표시합니다.
- 검사, [UXP 파일 저장 선택](https://developer.adobe.com/premiere/uxp/uxp-api/reference-js/modules/uxp/persistent-file-storage/file-system-provider), 새 파일의 정확한 경로 확인 및 별도 승인 클릭은 분리된 단계입니다. 선택 프로젝트·시퀀스·클립 소스/트랙/시각·효과 목록·정적 값이 바뀌면 재검사를 요구합니다. 파일 선택 취소·잘못된 확장자·상대/네트워크 경로·경로 변경·승인 미실행은 호스트 생성 호출 없이 거부합니다. 호스트의 공식 SCALE enum과 현재 Opacity 객체를 전달하고 숫자 Type 추정·XML 생성·고유 효과 파라미터 ID 조작은 하지 않습니다. 호출 전에 한 번의 승인을 소진하고 실패 시 자동 재시도하지 않습니다. 당시 호스트 상태를 재확인하지만 비동기 호스트 내부 동작의 원자성과 숨겨진 매개변수 데이터를 검증하지 않았습니다. 파일 선택은 request-only이며 외부 네트워크 권한·프로젝트 수정 명령·미디어 파일 읽기는 없습니다.
- 실제로 호스트가 true를 반환할 경우에도 해당 호출의 성공 응답만 표시하며 프리셋 설치, 재가져오기, 값/프레임 동등성은 인증하지 않습니다. `.cutpreset.json`은 그대로 별도 자사 포맷입니다. PST-04 독립 내보내기와 MCP 미연동 상태는 그대로 유지합니다.

검증: `node --test qa/test_premiere_preset_host_export.cjs`의 가상 호스트 계약 및 패널 동작 8/8만 통과했습니다. 기존 Cut Studio 정적 매니페스트 검사는 이 패널을 Premiere 27.1.0 이상, panel 1개, request-only 파일, 네트워크 미선언, 실행 없음으로 식별합니다. 실제 Adobe 앱을 실행하거나 `.prfpset` 파일을 생성하지 않았고, 가상 파일을 실제 프리미어 프리셋으로 표시하지 않습니다.

실제 승인된 27.1 이상 폐기용/합성 프로젝트가 마련되면, 수동으로 고정 Opacity 값을 설정(예: 65%)한 클립에서 공식 패널 생성본과 Premiere의 효과 메뉴 수동 생성본을 따로 저장해 보십시오. 기존 경로 충돌 거부, 실제 파일 작성 및 독립 PRFPSET 읽기, Premiere 재가져오기, 다른 길이의 영상 클립에 적용한 효과 값과 기준 프레임을 비교해야 합니다. 실제 애니메이션·Scale/In/Out 및 Cut Studio 효과 직접 변환은 별도 계약과 검증이 필요합니다.
