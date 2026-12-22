# QA-02: 컷 스튜디오 자체 효과 프리셋 재현성 (부분 검증)

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_cross_profile_preset_fidelity_browser.cjs
```

0.48.0 기준, 별도로 띄운 두 로컬 서버와 새 Chrome 프로필에서 합성 H.264/AAC 원본을 각각 가져옵니다. 서로 다른 미디어 ID를 사용하며, 브라우저 저장 프리셋은 양쪽 모두 비어 있습니다. 원본 쪽에서 다운로드한 `.cutpreset.json` 파일만 대상 쪽에 옮깁니다. 클립 시작점·길이·원본 위치와 마스크, 오디오 게인·EQ는 각 프로젝트에 따로 지정하며 프리셋으로 옮기지 않습니다.

| 검사 | 기준 |
|---|---|
| 재적용 값 | 밝기·채도·대비·크기, 크로마 키→포스터화 순서와 매개변수, 위치·불투명도 키를 정확히 보존 |
| 원본 및 대상 데이터 | 원본 프로젝트 보존, 양쪽 미디어 바이트 일치, 대상 마스크·오디오 설정·클립 범위 그대로 유지. 취소 및 미지원 마스크/오디오 필드를 넣은 파일을 저장 후 비교해도 대상 변경 없음 |
| 영상 | 실제 투명 ProRes 4444 720p 파일 12프레임. 0·5·10번 프레임에서 보이는 RGB 채널 최대 오차 1/255, 알파 오차 0/255. 내부 크로마 키 픽셀은 투명하고 움직임·불투명 변화는 실제로 있어야 함 |
| 음성 | 실제 48kHz 스테레오 PCM24를 디코딩. 대상 파일 적용 전·후 그리고 참조 출력 모두 샘플별 오차 0. 무음을 통과시키지 않음 |

관측한 최대 RGB·알파·PCM 차이는 모두 0이었습니다. 세 표본 위치의 가시 영역은 X 294–601, 438–745, 649–956 px였고, 전경 알파는 255/202/149, 키잉한 안쪽 표본은 모두 0이었습니다. 비무음 PCM 비교 길이는 115,200바이트입니다.

이 검증은 **자체 v1 시각 프리셋**의 재현성을 다룹니다. 마스크와 오디오 효과를 프리셋에 넣어 전송했다는 의미가 아니며, Adobe 원본 앱 설정·출력, 외부 Adobe 프리셋, 전체 효과 조합이나 여러 배포 버전 간의 호환성을 평가하지 않았습니다.

## 별도 외부 대조: Kdenlive Video Equalizer의 밝기 (부분 검증)

기존 Kdenlive 26.12 macOS 번들의 기본 Video Equalizer 정의
(`Contents/Resources/effects/avfilter_eq.xml`, SHA-256
`f6a52bcdcdf2a5f5a8b765afb44df23862335cf68921169aed73cecd73b0c49a`)와
같은 번들의 MLT 7.43.0 `melt`로 `avfilter.eq`의 밝기만 바꿉니다.
Kdenlive GUI 프로젝트나 외부 플러그인을 불러오지 않습니다. 컷 스튜디오는
별도 Chrome 프로필·서버에서 자체 시각 프리셋 파일을 승인해 불러오고,
저장된 값을 검사한 다음 실제 MP4 출력을 디코딩합니다. Kdenlive 쪽은
무손실 FFV1 출력으로 비교합니다.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
  CUT_STUDIO_KDENLIVE_BUNDLE=/path/to/kdenlive.app \
  PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_kdenlive_brightness_reference_browser.cjs
```

30fps, 720p, 12프레임의 합성 회색 계단 영상입니다. 생성 시 프레임마다
휘도가 달라지도록 했으며 인덱스 0·5·11에서 5개 위치의 샘플을 비교합니다.
기본 밝기 0에서는 디코딩된 8비트 회색 15개 표본이 전부 일치했습니다.
아래는 프레임 인덱스 5의 결과입니다.

| 설정 | 어두움 → 밝음의 회색값 |
|---|---|
| 두 프로그램 모두 밝기 0 | 24, 71, 118, 164, 211 |
| Kdenlive 기본 Video Equalizer 밝기 +0.20 | 83, 129, 176, 222, 255 |
| 컷 스튜디오 자체 프리셋 밝기 +0.20 | 29, 85, 142, 197, 253 |

Kdenlive 쪽은 포화되기 전 거의 일정한 값이 더해졌고, 컷 스튜디오는
기존 밝기에 비례해 변화했습니다. 따라서 같은 이름과 숫자를 그대로
옮기면 시각 결과가 보존되지 않습니다. 이는 Kdenlive 번들의 내장
효과와 컷 스튜디오 자체 프리셋의 **동작 차이를 재현한 대조 검사**입니다.
Kdenlive 프리셋 파일 가져오기/GUI 왕복이나 Adobe 프리셋의 설정·출력,
효과 전체나 오디오 호환성을 증명하지 않습니다. QA-02는 여전히 부분 완료입니다.

### `eq=brightness` 후보의 색상 대조

```sh
CUT_STUDIO_KDENLIVE_BUNDLE=/path/to/kdenlive.app python3 qa/test_kdenlive_luma_bounds.py
```

가로 10단계 휘도와 세로 세 가지 색차를 담은 320×180 합성 H.264를
제한 범위와 전체 범위 BT.709로 각각 표시한 뒤, 기존 MLT 7.43.0 내장
Video Equalizer와 독립 FFmpeg `eq=brightness`를 각각 적용했습니다.
0, +0.20, −0.20 모두에서 첫 프레임 전체의 Y 평면은 일치했지만,
U/V **출력**은 아래처럼 달랐습니다. 밝기 0에서도 같은 차이가 있어
밝기 연산보다는 두 경로의 색차 처리 차이임을 보여줍니다. 정확히 어느
색변환 또는 샘플링 단계에서 생기는지는 이 검사로 단정하지 않습니다.

| 소스 범위 표시 | Y 최대 코드 차이 | U 최대 코드 차이 | V 최대 코드 차이 |
|---|---:|---:|---:|
| 제한 | 0 | 14 | 16 |
| 전체 | 0 | 12 | 13 |

또한 제한 범위 표시 소스의 +0.20 결과에서 디코딩 Y 코드가 255까지
나왔습니다. 단순히 밝기를 더한 후 16–235로 자르는 구현이 이 벤치마크의
출력과 동일하지 않다는 뜻입니다. 색상 및 브라우저 미리보기까지 일치한다고
검증하지 않았으므로 호환 모드를 추가하지 않았습니다. 기존 컷 스튜디오
밝기 값과 프로젝트 해석은 바뀌지 않습니다.

## 좁은 외부 대조: 좌우·상하 반전

컷 스튜디오 효과 스택에서 좌우/상하 반전을 별개로 켜고 순서대로
조합할 수 있습니다. 저장·재열기와 자체 시각 프리셋에서 효과 종류·
순서·켜짐 여부를 보존합니다. 미리보기와 출력에서는 좌표만 대칭으로
바꾸고, 샘플한 픽셀의 알파도 함께 옮깁니다.

기존 로컬 Kdenlive 번들의 기본 효과 정의 `avfilter_hflip.xml`,
`avfilter_vflip.xml`을 확인한 후, 같은 번들의 MLT `melt`에서 해당
내장 효과만 실행했습니다. 외부 플러그인이나 사용자 프로젝트는
불러오지 않았습니다. 이 시험의 MLT 프로세스는 쓰기를 임시 폴더
안으로 제한하고 네트워크를 막았습니다.

| 동작 | 중앙에서 떨어진 사분면 휘도 표본의 최대 코드 차이 |
|---|---:|
| 비활성 | 0 |
| 좌우만 | 0 |
| 상하만 | 0 |
| 두 축 | 0 |

같은 비대칭 720p/30fps 회색 영상을 양쪽에서 렌더했습니다. 각 동작의
0·2·5번 프레임에서 서로 다른 값의 4개 영역을 비교했습니다. 별도
색·알파 PNG에서는 실제 Chrome 미리보기와 ProRes 4444에 반전된
표본이 나타났고, 디코딩 알파는 기대값에서 1코드 이내였습니다. 이
측정은 Kdenlive의 프로젝트/프리셋 가져오기나 전체 색 경로·오디오
효과의 호환을 확인한 것이 아닙니다.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_KDENLIVE_BUNDLE=/path/to/kdenlive.app \
  PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 12 node qa/test_mirror_effects_browser.cjs
```

## RGB 채널 바꾸기: 매핑 규칙 대조, 절대 색 차이는 남음

효과 스택에서 각각의 R/G/B 출력에 기존 R/G/B 중 하나를 지정할 수
있습니다. 기본 RGB는 아무것도 바꾸지 않고, 원하는 두 채널만
맞바꾸거나 하나의 입력 채널을 세 출력으로 복제할 수 있습니다.
알파는 재배치하지 않습니다. 임의의 가중치, Kdenlive 파일 가져오기,
Adobe 프리셋 지원을 추가한 기능은 아닙니다.

같은 720p/30fps 6프레임 비대칭 색상 영상을 자체 효과와 기존 Kdenlive
번들의 `avfilter.colorchannelmixer` 0/1 행렬로 각각 렌더했습니다.
각 도구에서 기본 출력의 채널 순서를 직접 바꾼 예상값과 실제 결과를
비교했고, 별도로 두 출력의 절대 RGB 차이도 그대로 기록했습니다.

| 설정 | 자체 기준으로 재배치 오차 (컷 스튜디오 / MLT 최대 코드) | 두 도구의 절대 RGB 차이 최대 코드 |
|---|---:|---:|
| 기존 순서 | 0 / 0 | 12 |
| R/B 교환 | 3 / 2 | 14 |
| G를 RGB로 복제 | 2 / 2 | 12 |

3프레임, 프레임마다 색이 다른 네 영역 중심을 비교한 값입니다.
기본 출력에서도 차이가 나므로 동일한 색을 재현한다는 뜻은 아닙니다.
Mac Chrome 미리보기와 별도 ProRes 4444 출력에서는 RGB가 실제로
바뀌고 기존 알파가 ±1 코드 이내로 유지됐습니다. 저장·재열기와 자체
시각 프리셋 적용에서도 설정이 유지됐습니다.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_KDENLIVE_BUNDLE=/path/to/kdenlive.app \
  PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 12 node qa/test_rgb_channel_route_browser.cjs
```

## 흑백 임계값: 중성 휘도와 알파 경계

흑백 임계값 효과는 BT.709 제한 휘도 코드(16–235), 또는 알파
코드(0–255)를 비교해 흑백 두 값으로 만듭니다. 임계값과 같은 샘플은
기본으로 흰색이며, 반전을 켜면 검은색입니다. 입력 알파를 바꾸는
마스크 생성 기능은 아닙니다. 출력에서 별도로 원래 알파를 보존하고,
긴 영상의 GEQ 처리는 1억 5천만 픽셀·프레임 계산 한도를 둡니다.

문서화된 [MLT Threshold](https://www.mltframework.org/plugins/FilterThreshold/)
동작을, 기존 Kdenlive 번들의 내장 `threshold`와 독립적으로 비교했습니다.
같은 720p/30fps 6프레임 중성 원본을 임계값 128과 132로 각각 처리해
0·2·5번 프레임의 네 영역을 샘플링했습니다. 경계값을 포함해 두
엔진의 디코딩 RGB 표본은 모두 일치했습니다. 별도의 투명 PNG에서는
40·127·128·210 알파의 표본으로 정상과 반전 동작을 검사했습니다.
127/128의 서로 다른 분류도 두 엔진에서 맞았고, 자체 ProRes 4444의
디코딩 알파는 동일 코덱의 효과 끄기 결과와 표본별로 같았습니다.
Mac Chrome 미리보기, 저장·재열기 및 자체 프리셋 재적용을 시험했습니다.
유색 입력 전체, HDR/임의 감마의 휘도 변환이나 Kdenlive/Adobe 파일을
가져오는 기능까지 검증했다는 뜻은 아닙니다.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_KDENLIVE_BUNDLE=/path/to/kdenlive.app \
  PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 12 node qa/test_binary_threshold_browser.cjs
```

## Kdenlive에서 저장한 제한된 효과 스택 XML 가져오기

클립 검사기의 **Kdenlive 효과 스택 XML**은 Kdenlive **Save Effect
Stack**의 `effectgroup` 형식 중 다음 항목만 지원합니다.

- 좌우 반전 `avfilter.hflip`과 상하 반전 `avfilter.vflip`.
- `avfilter.colorchannelmixer`의 명시적 RGB 3×3 고정 0/1 행렬.
  출력 채널마다 입력 하나를 고르는 경우만 허용합니다.
- 흑백 임계값 `threshold`: 정수 `midpoint` 또는 고정 단일 `0=N`,
  `use_alpha` 0/1, 선택적인 내장 MLT `invert` 0/1.
- 효과 1–8개, 파일 최대 48 KiB. 원래 순서대로 적용하고, 확인을
  받기 전에는 클립을 더하거나 바꾸지 않습니다. 다른 클립 설정,
  미디어, 타임라인 배치와 기존 모션은 건드리지 않습니다.

지원하지 않는 효과 하나라도 섞였거나, 누락된 행렬 계수, 가중치,
다중 키프레임이나 움직이는 임계값, 사용자 정의 코드, DTD/외부 엔티티, 다른 문서 형식이
있으면 전체를 거절합니다. 원본 타임라인에 해당하는 `parentIn`은
효과가 모두 정적이므로 적용하지 않습니다. Kdenlive 프로젝트 자체,
개별 사용자 효과 XML, Adobe 파일, 임의의 효과나 전체 프로젝트 저장은
지원 범위가 아닙니다.

검증 파일은 Kdenlive 소스의 `EffectStackView::slotSaveStack`와
`EffectItemModel::toXml` 직렬화로부터 구성한 합성 예입니다. 실제
Kdenlive GUI에서 다시 내보낸 파일이라는 뜻은 아닙니다. Mac Chrome에서
미지원 파일과 취소가 무변경인 것을 확인한 뒤, 좌우 반전→R/B 교환→
상하 반전을 실제 적용·저장·재열기하고 출력했습니다. 동일 작업을 기존
공식 Kdenlive 번들의 MLT에서 재생했을 때, 각 도구의 기본 출력에
대한 예상 채널·좌표 변환과 비교한 최대 오차는 컷 스튜디오 3, MLT 2
RGB 코드였습니다. 두 도구의 절대 RGB 차이는 최대 14코드로 남았습니다.

```sh
python3 -m unittest discover -s qa -p test_kdenlive_effect_stack.py
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_KDENLIVE_BUNDLE=/path/to/kdenlive.app \
  PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 12 node qa/test_kdenlive_effect_stack_browser.cjs
```


### Kdenlive 흑백 임계값 스택 XML의 독립 대조

번들 `threshold.xml`의 Kdenlive 기본 화면에는 `midpoint`와
`use_alpha`가 있고, 내부 MLT 옵션인 `invert`는 해당 화면에 나오지
않습니다. 저장 스택에 `invert`가 없으면 반전하지 않고, 이 데이터
필드가 명시된 경우에는 정확한 0/1만 지원합니다. `0=128`처럼
처음 위치에 한 키만 있는 값은 고정이며, 이후 위치나 여러 키가 있는
경우에는 이미 알아볼 수 있는 반전 효과가 함께 있더라도 파일 전체를
거절합니다.

Mac Chrome에서 임계값을 XML로 불러오고 승인한 뒤 다시 열었으며,
내장 MLT에도 같은 단일 키 값으로 적용했습니다. 중성 클립의 128/132
두 값에서 테스트한 디코딩 RGB 값의 차이 0, 알파 127/128의 분류는
정상·반전 모두 같았습니다. 자체 ProRes 4444의 디코딩 알파는 효과를
끈 동일 코덱 출력과 일치했습니다. 포맷은 소스 직렬화로부터 구성한
합성 사례이며, Kdenlive UI에서 반전 항목을 편집하거나 파일을 앱 간
왕복했다는 의미는 아닙니다.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_KDENLIVE_BUNDLE=/path/to/kdenlive.app   PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 12 node qa/test_binary_threshold_browser.cjs --import-stock
```

### Kdenlive 고정 오디오 볼륨: 실제 PCM 대조

번들의 Kdenlive `volume.xml`에 맞춘 **Save Effect Stack**의
`type="customAudio"`에서, `volume` 하나의 `level`만 가져옵니다.
[MLT Volume 정의](https://www.mltframework.org/plugins/FilterVolume/)에
따라 단위는 dB입니다. −36…+6 dB의 정적 숫자(또는 초기값만 있는
`0=숫자`)를 기존 클립 볼륨 (10^{dB/20})으로 옮깁니다.
클립에 자체 볼륨이 있다면 곱하지 않고 교체합니다. 다른 오디오·시각
효과, 트랙 게인, 소스 범위와 클립 위치는 유지합니다. 소리가 분리된
영상, 리타임·정지 프레임·멀티캠은 적용하지 않습니다. 애니메이션,
정규화, 채널별 마스크, 여러 오디오 효과는 전체 거절합니다.

Mac Chrome에서 0, −6, +3 dB의 스택을 실제로 가져오고 미리 확인한 뒤
저장·재열었습니다. 취소·미지원 값은 그대로 남았습니다. 같은 두 채널
합성 48 kHz WAV를 공식 번들의 내장 MLT Volume에도 적용해, 마스터
처리 전 Cut Studio 트랙 스템과 비교했습니다. 각 채널 19,200샘플을
PCM24로 비교했을 때 두 엔진의 최대 차이는 각각 0·1·2 코드이며,
측정한 자체 게인은 0, −6.000004, +3.000003 dB입니다. 이는 클립
게인과 출력 타이밍을 검증한 것으로, 서로 다른 마스터 리미터나 그 외
효과를 거친 전체 프로젝트 출력이 일치한다는 뜻은 아닙니다.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_KDENLIVE_BUNDLE=/path/to/kdenlive.app \
  PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 12 node qa/test_kdenlive_volume_stack_browser.cjs
```

### Kdenlive의 저장 스택 XML 형식으로 내보내기

클립 검사기에서 **Kdenlive 효과 스택 저장**을 누르면 이미 검증한
내장 효과(좌우·상하 반전, 0/1 RGB 채널 선택, 고정 흑백 임계값)의
켜진 행 1–8개를 순서대로 저장합니다. 미지원 또는 꺼진 효과가 있으면
그 행만 빼지 않고 저장을 거절합니다. **Kdenlive 클립 볼륨 저장**은
조건에 맞는 오디오 및 영상 클립의 고정 볼륨 한 개를 −36…+6 dB
범위에서 최대 소수 8자리로 저장합니다. 무음, 이 범위 밖 게인,
위치·원본·마스크·트랙 설정은 해당 XML의 전송 범위가 아닙니다.

실제 Mac Chrome 다운로드 파일을 새로 읽어 확인 후 다시 적용했습니다.
좌우 반전→R/B 교환→상하 반전은 순서를 유지했습니다. 다운로드한
RGB 행렬을 독립적으로 읽고 기존 공식 Kdenlive 번들의 MLT로 적용한
결과, 각 도구의 자체 기준 예상값과 차이는 컷 스튜디오 3, MLT 2
코드였고, 양쪽의 절대 RGB 차이는 최대 14였습니다. 내보낸 임계값
XML 재적용 후 중성 휘도 시험은 두 엔진 사이 0코드, 투명도 경계는
같은 흑백 판정을 유지했습니다. 내보낸 볼륨 XML의 필드값을 MLT로
적용했을 때 48kHz 스테레오 채널당 19,200개 스템 샘플에서 0, −6,
+3 dB의 엔진별 차이는 최대 0·1·2 PCM24 코드였습니다.

Kdenlive의 소스 직렬화/등록 형태와 번들의 실제 내장 필터를 대조한
것이며 Kdenlive GUI에서 다운로드한 파일을 설치하거나 프로젝트를
열어 저장한 검증은 아닙니다. 기존 앱 설정·사용자 파일은 건드리지
않았습니다.

```sh
export CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_KDENLIVE_BUNDLE=/path/to/kdenlive.app
nice -n 12 node qa/test_kdenlive_effect_stack_browser.cjs --roundtrip-export
nice -n 12 node qa/test_binary_threshold_browser.cjs --import-stock --roundtrip-export
nice -n 12 node qa/test_kdenlive_volume_stack_browser.cjs --roundtrip-export
```
