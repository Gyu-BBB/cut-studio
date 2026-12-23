# MSK-05: 실제 촬영 영상 마스크 추적 (부분 검증)

**원본:** Nesnad, [Aix galericulata 2016 07 10.webm](https://commons.wikimedia.org/w/index.php?title=File:Aix_galericulata_2016_07_10.webm&oldid=787164937), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 사람이 없는 오리 영상입니다. 공식 원본 소스와 SHA-256은 `fixtures/msk05-real-camera.json`에 고정되어 있습니다. 이 저장소에는 영상, 프레임, 파생 영상, 결과물을 커밋하지 않습니다.

```sh
curl -fL https://upload.wikimedia.org/wikipedia/commons/2/27/Aix_galericulata_2016_07_10.webm -o /tmp/msk05-duck-source.webm
CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/bin:/bin \
  node qa/test_real_camera_mask_browser.cjs /tmp/msk05-duck-source.webm
```

- **가공과 수동 기준:** 원본의 2.9초부터 4초, 음성 제거, 320×180/30fps로 로컬 변환합니다. 12프레임마다 총 10번, 부리와 머리 깃털(목 제외) 외곽을 추적 실행 전에 프레임 이미지에서 육안으로 표시했습니다. 첫 프레임 상자를 마스크로 사용했으므로 나머지 9개가 첫 위치 밖의 검증점입니다. 수동 상자는 1명의 독립 참조이며, 여러 사람 간의 라벨 일치도는 측정하지 않았습니다.
- **실제 앱:** 분리된 브라우저에서 사각형 **마스크 추적**을 실행해 저장·다시 열었습니다. 유지된 위치 키를 앱 미리보기와 동일한 샘플러로 평가하고, 선택한 84번 프레임은 실제 PNG의 알파 영역을 별도로 디코딩했습니다. IoU는 예측·수동 상자의 교집합/합집합, 중심 오차는 320×180 좌표에서 계산합니다.
- **이탈 기준:** 수동 상자 IoU <0.65 또는 중심 오차 >10 px의 프레임 번호를 기록합니다. 이 임계치는 이 작은 예제의 QA용이지 실사용 성능 보증이 아닙니다.

| 지표 | 추적 | 첫 마스크 고정 |
|---|---:|---:|
| IoU 중앙값, 10점 | 0.822 | 0.776 |
| 중심 오차 중앙값 | 4.227 px | 5.036 px |
| 추적 최저 IoU / 최대 중심 오차 | 0.723 / 7.262 px | — |
| 추적 이탈 감지 | 0/10 | — |

표본 84의 실제 PNG 알파 상자는 기준과 IoU 0.810, 중심 오차 4.981 px였습니다. 마지막 표본(108)의 IoU가 0.723으로 가장 낮았습니다. 이 한 영상에서는 고정 상자 대비 개선 폭이 작았으므로 일반 성능으로 확대 해석하지 않습니다.

**실패 검증:** 같은 4초 구간의 1.5–2.5초에 전체를 회색으로 가린 통제판과, 원본 2.5초부터의 파생 영상에서 시작 방향을 바꿔 옆모습이 드러나는 자연스러운 머리 회전 사례를 별도로 검증했습니다. 두 요청 모두 앱이 추적 단서 부족(HTTP 400)을 알렸고, 부분 키나 수정된 마스크가 저장되지 않았습니다. 실제 머리 회전은 올바르게 추적했다는 뜻이 아니라, 현재 구현이 거절하는 일상적인 변화 사례입니다. 회색 장면은 의도적으로 합성했으며 자연 가림 영상으로 세지 않습니다.

이 검증은 **촬영 원본 한 편과 그 겹치는 파생 구간**에만 해당합니다. 기능명세의 독립 실촬영 10개, 조명·속도·대상 다양성, 자연스러운 전체 가림 이후 재획득, 회전·크기 추적 모드, 연속 프레임 성공률은 아직 미검증입니다.

## 독립 원본 2: 멀어지는 검은 공

**원본:** 13hartc, [Happy vs. Sad Ball](https://commons.wikimedia.org/w/index.php?title=File:Happy_vs._Sad_Ball.webm&oldid=1292106990), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). 앞뒤 손이 보이는 부분은 제외하고 원본 11.6–14.8초에서 공, 실험대와 배경 가구만 보이는 부분을 대상으로 사용했습니다. 음성은 제외했습니다. 원본·파생본·프레임은 커밋하지 않았고 링크, 해시와 수동 좌표만 저장했습니다.

```sh
curl -fL https://upload.wikimedia.org/wikipedia/commons/f/f3/Happy_vs._Sad_Ball.webm -o /tmp/msk05-ball-source.webm
CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/bin:/bin \
  node qa/test_real_ball_mask_browser.cjs /tmp/msk05-ball-source.webm
```

- 320×180, 30fps 파일로 변환하고, 추적을 돌리기 전에 9프레임 간격 11개에서 보이는 공 외곽(그림자 제외)을 육안으로 표시했습니다. 공의 폭이 14px에서 7px까지 줄었으며 나무 레일과 물체가 겹치는 복잡한 배경입니다. 실제 거리 변화로 인해 공이 작아진 사례이지 카메라 줌이나 회전 단독 시험은 아닙니다. 앱의 초기 마스크는 공 주변을 포함하는 20×20px 상자입니다.
- 실제 Mac Chrome에서 별도 프로젝트 두 개로 평행이동 모드와 회전·크기 모드를 각각 실행했습니다. **두 모드 모두 추적 단서 부족으로 거절(HTTP 400)**했고, 저장 후 마스크 위치·모양은 그대로이며 부분 키가 없었습니다. 출력 궤적이 없으므로 두 모드의 IoU나 이탈률을 성공값으로 기재하지 않습니다. 비교용으로 초기 상자를 고정했을 때의 수동 기준 대비 중심 오차는 중앙값 106.780px, 최대 146.876px였습니다. 고정 상자 수치는 추적기 성능이 아닙니다.
- 표본 프레임과 두 동작 모드는 독립 영상 개수로 세지 않습니다. 현재 집계는 아래를 참고하세요.

## 독립 원본 3·4: 실제 잠수와 회전 날개

- **Rhododendrites**, [Ruddy duck diving (12081)](https://commons.wikimedia.org/w/index.php?title=File:Ruddy_duck_diving_(12081).webm&oldid=1054306500), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). 원본 0.2–4.6초, 사람 없이 오리와 물결만 있는 숏. 마스킹 대상은 물 위 몸통(반사 제외). 수동으로 6개 가시 상자와 5개 완전 잠수 표본을 먼저 표시했습니다.
- **Pieter Delicaat**, [Pivoting PM18-01](https://commons.wikimedia.org/w/index.php?title=File:Pivoting_PM18-01.webm&oldid=426186568), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). 원본 0.2–4.6초, 가로로 요 회전하는 수직 풍력 날개와 움직이는 나뭇잎의 실촬영 숏. 지지대를 제외한 **보이는 날개 전체의 외곽 상자** 11개를 먼저 표시했습니다. 개별 날개 각도·정체성이나 카메라 줌을 추적하는 시험은 아닙니다.

```sh
curl -fL 'https://upload.wikimedia.org/wikipedia/commons/2/2e/Ruddy_duck_diving_%2812081%29.webm' -o /tmp/msk05-dive.webm
curl -fL 'https://upload.wikimedia.org/wikipedia/commons/f/fd/Pivoting_PM18-01.webm' -o /tmp/msk05-pivot.webm
export CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/bin:/bin
node qa/test_real_object_mask_browser.cjs /tmp/msk05-dive.webm dive
node qa/test_real_object_mask_browser.cjs /tmp/msk05-pivot.webm pivot
```

두 케이스 모두 테스트 로컬에서 원본 SHA-256을 검증하고, 음성 제거와 320×180/30fps 변환만 합니다. 정해진 출처/구간/표식은 각 JSON에 보존합니다. 자동 다운로드하지 않고 영상 자체를 커밋하지 않습니다. 공통 앱 시험은 기존 공의 검증도 지원합니다(`ball`).

| 케이스 | 평행이동 | 회전·크기 | 초기 마스크를 고정했을 때의 중심 오차 (중앙값/최대) |
|---|---|---|---:|
| 잠수 | 단서 부족으로 거절 | 안정적 추적 불가로 거절 | 8.057 / 21.477 px (보이는 6점만) |
| 풍력 날개 외곽 | 단서 부족으로 거절 | 안정적 추적 불가로 거절 | 3.162 / 12.021 px |

모두 실제 Mac Chrome에서 HTTP 400을 받고 저장 후 부분 추적 키와 마스크 변경이 없음을 확인했습니다. 낮은 신뢰도의 결과를 남기지 않는 검증은 통과했지만, **회전 대상 추적에 실패한 것**입니다. 잠수 쪽은 전체 구간이 거절됐으므로 정확히 어느 프레임의 관측으로 거절됐는지 단정할 수 없습니다. 두 영상 모두 자동 궤적이 반환되지 않아 추적기 자체 IoU·이탈률은 산출하지 않았습니다. 고정 수치는 앱 추적 결과가 아닙니다.

## 독립 원본 5·6: 몸이 늘어나는 자벌레와 밝기가 바뀌는 달팽이

- **dcz**, [A moving caterpillar](https://commons.wikimedia.org/w/index.php?title=File:A_moving_caterpillar.webm&oldid=778567155), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). 실촬영 원본에서 난간 위를 이동하는 자벌레의 보이는 윤곽만 표시(난간 제외). 얇은 대상이 펴졌다 오므라들며 움직입니다.
- **Rick Hoppmann**, [Cepaea nemoralis Footage](https://commons.wikimedia.org/w/index.php?title=File:Cepaea_nemoralis_Footage.webm&oldid=853186284), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 실촬영 원본에서 앞쪽 가지와 달팽이 몸통을 제외한 노란 껍질 윗부분을 표시했습니다. 앞부분의 페이드인 때문에 상자를 신뢰할 수 없는 처음 두 표본(0·12)은 좌표를 달거나 가림으로 세지 않았습니다. 자연 조도 시험이 아니라 **영상 밝기 변화** 시험입니다.

```sh
curl -fL --max-filesize 11000000 --max-time 25 'https://upload.wikimedia.org/wikipedia/commons/d/d7/A_moving_caterpillar.webm' -o /tmp/msk05-caterpillar.webm
curl -fL --max-filesize 11000000 --max-time 25 'https://upload.wikimedia.org/wikipedia/commons/8/8d/Cepaea_nemoralis_Footage.webm' -o /tmp/msk05-snail.webm
export CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/bin:/bin
node qa/test_real_object_mask_browser.cjs /tmp/msk05-caterpillar.webm caterpillar
node qa/test_real_object_mask_browser.cjs /tmp/msk05-snail.webm snail
```

두 영상은 각각 0.5초부터 4.4초를 음성 없이 320×180/30fps로 변환합니다. 아래의 독립 좌표는 추적기를 실행하기 전에 같은 FFmpeg 필터 순서로 생성한 접촉 시트에서 육안으로 하나씩 표시한 기준입니다. 라벨 작성자는 한 명이며, 여러 사람의 일치도는 측정하지 않았습니다. 원본 파일은 SHA-256으로 확인하고 영상/프레임을 버전 관리에 포함하지 않습니다.

| 케이스 | 수동 가시 상자 | 평행이동 | 회전·크기 | 고정 초기 상자 중심 오차 (중앙값/최대) |
|---|---:|---|---|---:|
| 자벌레 | 11 | HTTP 400 거절 | HTTP 400 거절 | 70.576 / 112.219 px |
| 달팽이 | 9 | HTTP 400 거절 | HTTP 400 거절 | 19.449 / 30.265 px |

새 2편에서 추적 판정은 **성공 0편, 거절 2편, 오차로 실패한 출력 궤적 0편**(모드별 총 4회 거절)입니다. 거절된 요청에는 부분 추적 키가 없으며, 실제 앱에서 저장해도 마스크 상태가 그대로인 것을 확인했습니다. 예측 상자가 없으므로 수동 검증점 20개에는 추적 IoU나 이탈률을 매길 수 없습니다. 여기서 실패하지 않았다는 뜻은 아닙니다. 향후 예측이 반환되면 같은 시험에서 IoU <0.65 또는 중심 오차 >10px인 프레임을 구분합니다.

## 독립 원본 7–10: 저대비·날갯짓·복합 회전·수직 이동

| 사례 | 원본과 라이선스 | 수동 표식 대상 |
|---|---|---|
| 토끼 | Fowler&fowler, [Rabbit browsing](https://commons.wikimedia.org/w/index.php?title=File:Rabbit_browsing.webm&oldid=824523614), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 배경과 색이 비슷한 몸통(머리와 주변 잎 제외) |
| 나비 | Psycho Mato (Chiyo Fushi), [Butterfly taking off in slow motion](https://commons.wikimedia.org/w/index.php?title=File:Butterfly_taking_off_in_slow_motion.webm&oldid=933564194), [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/) | 날갯짓과 이륙 중 보이는 날개·몸(잎 제외). 슬로모션 원본이라 실제 속도를 대표하지 않음 |
| 이중 진자 | Frank Stollmeier·Manuel Schottdorf, [Two double pendula](https://commons.wikimedia.org/w/index.php?title=File:Two_double_pendula.webm&oldid=1191816679), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 서로 겹쳐 움직이는 가동부 전체의 외곽(고정 지지대·눈금·작동 막대 제외). 개별 봉의 정체성·재획득 시험 아님 |
| 다람쥐 | WizzSilent, [Squirrels running up the wall](https://commons.wikimedia.org/w/index.php?title=File:Squirrels_running_up_the_wall.webm&oldid=1188751346), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | 벽을 수직으로 옮겨가는 다람쥐의 실루엣(꼬리 포함). 고정 카메라나 카메라 줌 시험 아님 |

재현: 각 JSON에 고정된 파일을 로컬에 받고, `sha256`이 다른 영상은 시험 전에 거절합니다. 내려받은 원본과 비교 프레임은 저장소에 넣지 않습니다.

```sh
export CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/bin:/bin
for name in rabbit butterfly pendula squirrels; do
  url=$(node -p "require('./qa/fixtures/msk05-camera-$name.json').originalMedia")
  curl -fL --max-filesize 12500000 --max-time 25 "$url" -o "/tmp/msk05-$name.webm" || exit 1
  node qa/test_real_object_mask_browser.cjs "/tmp/msk05-$name.webm" "$name" || exit 1
done
```

원본 0.3–4.7초만 음성을 제거해 320×180/30fps로 바꿨습니다. 각 사례에서 실행 전에 0~120번 프레임 중 12프레임 간격 11개를 육안으로 지정했습니다(총 44점, 라벨 작성자 1명, 첫째는 초기 상자). 합격 기준은 앞 시험과 같이 IoU ≥0.65 및 중심 오차 ≤10px입니다. 거절한 경우에는 일치율을 계산하지 않았습니다.

| 사례 | 평행이동 | 회전·크기 | 출력 궤적 이탈 |
|---|---|---|---|
| 토끼 | 반환, 중앙 IoU 0.797, 최저 0.500, 중앙/최대 중심 오차 2.932/8.994 px | 거절 | 3/11 (프레임 96·108·120, 모두 IoU 미달), 초기 표식 제외 3/10 |
| 나비 | 거절 | 거절 | 측정 불가 |
| 이중 진자 | 거절 | 거절 | 측정 불가 |
| 다람쥐 | 거절 | 거절 | 측정 불가 |

실제 Mac Chrome에서 총 8회 중 1회 궤적 반환(기준 미달 포함), 7회 거절(HTTP 400)이며, 거절된 모든 요청은 부분 키가 없고 저장한 클립을 바꾸지 않았습니다. 토끼의 고정 초기 상자는 중앙/최대 중심 오차 4.000/7.071px입니다. 움직이는 상자가 중앙값에서는 나았지만 최악 오차에서는 불리했고, 전체 통과로 세지 않았습니다. 이번 검증에서 알고리즘을 변경하지 않았습니다.

**독립 촬영 원본 10편:** 한 모드라도 궤적을 반환한 원본 2편(평가 표본을 모두 통과한 1편, 표본 이탈이 나온 1편), 궤적을 반환하지 않은 원본 8편입니다. 10편의 표본 요건을 채웠다는 뜻이지 안정적인 실제 추적을 검증한 것이 아닙니다. 자연스럽게 완전히 가려졌다가 다시 나오는 대상의 성공적 재획득, 카메라 줌, 실측 조명 변화, 프레임 전체 기준 연속 성공률과 각도/스케일 수치 정확도는 미검증입니다.

## 작은 마스크: 원본 해상도 안에서 추적 단서 보존

기존 회전·크기 추적은 너비 128의 분석 이미지에서 마스크 내부 표본 반경이
5px보다 작으면 거절했습니다. 이제 **그 이유만으로 거절되던 작은 사각형·타원**
중 원본에 필요한 실제 샘플이 있는 경우, 너비 256의 종횡비 보존 분석 이미지로
같은 최소 표본 반경과 상관·중복 후보 기준을 한 번 적용합니다. 작은 영상의
업스케일, 다른 실패에 대한 자동 재시도, 신뢰도 기준 완화는 하지 않습니다.
원래 분석 크기로 충분한 대상과 평행이동 추적은 그대로입니다. 비교 중 분석
해상도를 모든 대상에 높인 방식은 나비 대신 배경을 따라가 폐기했습니다.

아래는 기존 해시로 확인한 동일 원본·수동 좌표·IoU/중심 기준의 재평가입니다.
토끼의 회전·크기는 이전에 표본 크기만으로 거절됐으나 이제 궤적을 반환합니다.

| 토끼 | 기존 평행이동 | 작은 영역 회전·크기 |
|---|---:|---:|
| IoU 중앙값 / 최저 | 0.797 / 0.500 | 0.888 / 0.594 |
| 중심 오차 중앙값 / 최대 | 2.932 / 8.994 px | 1.544 / 7.159 px |
| 표식 이탈 | 3/11 (96·108·120) | 1/11 (120) |

기준상 마지막 표본은 여전히 실패입니다. 오리의 기존 평행이동 결과는 같고,
기존에 두 모드에서 궤적이 없던 나머지 8편에서도 잘못된 새 궤적을 내지 않고
거절했습니다. 대상 종류 전반의 성능이나 자연 가림 이후 성공적 재획득은
아직 검증되지 않았으므로 이 항목은 부분 구현입니다.

합성 소형 회전 표적은 별도의 텍스처와 알려진 선형 이동·회전을 사용했습니다.
Mac Chrome의 저장·재열기 미리보기와 실제 PNG 알파에 같은 회전·크기가 반영됐고,
기준 35°/1.43배 대비 마지막 저장 측정은 34.5°/1.44배입니다. 무늬 없는 표적,
중간 가림, 겹치는 반복 패턴, 해상도가 부족한 원본은 키 없이 거절했습니다.

    CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin \
      nice -n 12 node qa/test_mask_similarity_browser.cjs --compact
    CUT_STUDIO_QA_LOOPBACK_ONLY=1 PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin \
      nice -n 12 node qa/test_real_object_mask_browser.cjs /path/to/rabbit.webm rabbit --compact-rabbit-regression

## 예측 궤적을 사용하는 짧은 가속 구간

평행이동에서 기존 탐색이 점수 부족으로 놓친 표적만, 직전 두 프레임의
속도와 방향이 일치하고 점수도 충분하면 조금 더 넓게 확인합니다.
처음 선택한 원래 템플릿을 유지하고, 더 넓은 후보 안에서 상관 ≥0.90,
멀리 떨어진 차순위 후보와 차이 ≥0.12, 예상 위치와 축별 5 분석 픽셀
이내를 모두 요구합니다. 가려진 동안 키를 만들거나, 낮은 점수의
위치를 연결하지 않습니다. 클립당 최대 네 번이며 다각형용 별도
시작 지점 또는 회전·크기 추적은 바꾸지 않았습니다.

기존 Mac 평가용 촬영 영상 열 편의 해시를 확인하고 같은 정규화와 시작
상자로 전후 평행이동을 비교했습니다. 오리·토끼의 기존 키는 같고,
기존에 거절했던 나머지 여덟 편도 여전히 거절했습니다. 실사 개선이나
가림 이후 재획득은 이 실험에서 입증하지 못했습니다.

별도의 합성 영상에서는 6Hz 분석 중심이 24·30·42·60·80·94·106px로
가속할 때 구버전은 거절했으나 새 방식은 일곱 지점을 모두 맞혔습니다.
Mac Chrome에서 결과를 저장하고 다시 열었으며, ProRes 4444의 해당
프레임에서 새 중심은 불투명하고 이전 위치는 투명한 것을 확인했습니다.
중간에 사라지거나 같은 모양의 후보가 둘이면 결과 키를 내지 않고
프로젝트를 그대로 뒀습니다. 단위 시험은 예상 궤적을 벗어난 경우도
거절하는지 확인합니다.

    python3 -m unittest discover -s qa -p 'test_mask_velocity_rescue.py' -v
    CUT_STUDIO_QA_LOOPBACK_ONLY=1 nice -n 12 node qa/test_mask_velocity_browser.cjs

## 실패한 분석 위치로 이동

새로운 마스크 추적이 이미 분석 중인 샘플에서 근거 부족 또는 혼동을
만나면, 검사기에 첫 실패 샘플을 표시하고 해당 위치로 이동할 수
있습니다. 재생 위치만 바뀌며, 기존 마스크/키를 덮어쓰거나 중간
추적 결과를 저장하지 않습니다. 샘플은 초당 6개이므로 표시 위치는
가장 가까운 타임라인 프레임이며, 원본 실시간 가림 시작점이라는
뜻은 아닙니다. 분석 전에 지원하지 않는 크기·구간 등으로 거절되면
관측된 실패 샘플이 없으므로 위치 버튼을 만들지 않습니다. 추적 계산과
합격 문턱을 바꾸지 않았습니다.

해시를 확인한 기존 공개 실촬영 10편을 실제 Mac Chrome에서 순차적으로
다시 실행했습니다. 완료 1편(오리), 일부 표본 이탈 1편(토끼), 두 방식
모두 거절 8편으로 기존과 같습니다. 토끼는 평행이동에서 3/11, 회전·크기
모드에서 1/11이 수동 표식 IoU 또는 중심 거리 기준을 넘었습니다.
16개 실패 모드 요청 가운데 15개에서 위치 이동을 확인했으며,
다람쥐 회전·크기 분석은 미지원 시작 조건에서 거절돼 위치가 없었습니다.

| 거절 사례 | 평행이동 첫 실패 프레임 | 회전·크기 첫 실패 프레임 |
|---|---:|---:|
| 공 | 50 (모호) | 15 |
| 잠수하는 오리 | 50 | 55 |
| 회전 날개 | 5 | 5 |
| 자벌레 | 35 (모호) | 35 |
| 달팽이 | 65 (모호) | 0 (시작 특징 부족) |
| 나비 | 40 (모호) | 20 (모호) |
| 이중 진자 | 30 | 30 |
| 다람쥐 | 10 (모호) | 분석 전 거절 |

전체 재현: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 nice -n 12 node qa/test_mask_camera_corpus.cjs <duck> <ball> <dive> <pivot> <caterpillar> <snail> <rabbit> <butterfly> <pendula> <squirrels>`
각 인자는 위의 권리·해시가 확인된 원본 파일 경로입니다. 네트워크
다운로드나 사용자 영상 읽기는 이 테스트가 하지 않습니다. 별도 합성
시험은 클립이 타임라인 2프레임에서 시작하고 세 번째 분석 샘플
(0.5초)에서 모호해질 때 이동 버튼이 17프레임을 가리키는지, 재열기
후 실패 표식이 남지 않는지 확인합니다.

어두운 실루엣의 연결영역 기반 대안도 개발용 공에 시험했으나 그림자와
겹치는 중간 프레임에서 안정적인 후보를 찾지 못해 제품에는 넣지
않았습니다. 재획득이나 실촬영 자동 추적 정확도 향상을 주장하지 않습니다.

## 희소 광류 후보 검토: 앱에는 반영하지 않음

Mac에 이미 설치돼 있던 OpenCV C++ 4.11로 [Shi–Tomasi와 피라미드
Lucas–Kanade](https://docs.opencv.org/4.x/d4/dee/tutorial_optical_flow.html)
후보를 별도로 시험했습니다. 마스크 안의 첫 프레임 점만 추적하며, 점을
추가하거나 가려진 구간을 건너뛰지 않습니다. 앞뒤로 추적했을 때 같은
위치에 돌아오는지, 점의 60% 이상이 유지되는지, 충분히 넓게 분포한
점이 같은 위치·회전·크기 변화를 가리키는지를 검사합니다. 조건을 하나라도
잃으면 해당 프레임에서 실패하고 부분 궤적을 내지 않습니다.

먼저 직접 생성한 움직이는 무명 텍스처에만 개발·검증했습니다. 중심 최대
오차 0.324px, 각도 0.717°, 배율 0.0036이었고, 전체를 가린 7번 표본에서
정확히 거절했습니다. 이후 알고리즘과 임계치를 변경하지 않고 해시가 고정된
촬영 원본 10편에서 기존과 같은 IoU ≥0.65 및 중심 오차 ≤10px 기준과
15개 키 상한으로 평가했습니다. 원본 10편은 이미 기존 추적기에 평가한
자료로, 새 후보를 개발하는 데 사용하지 않았습니다.

| 방식 | 평가 표본 모두 충족 | 일부 표본 미달 | 출력 거절 |
|---|---:|---:|---:|
| 기존 맥 Chrome 평가 (앱의 두 모드 가운데 가장 좋은 판정) | 1 | 1 | 8 |
| 이번 독립 로컬 후보 (유사변환 하나) | 0 | 1 | 9 |

토끼 후보는 IoU 중앙값 0.857, 최대 중심 오차 7.334px였지만 120번 표본은
IoU 기준에 미달했습니다. 이전에 통과한 오리도 후보는 분포·일치 조건
때문에 거절했습니다. 공·자벌레·달팽이·잠수 사례는 일부 점의 앞뒤 일치가
무너졌고, 다른 사례도 시작 영역의 유효 점 또는 기하 조건을 충족하지
않았습니다. 시험 코드는 시스템 설치·앱 내 모드·자동 대체 동작을 추가하지
않습니다. 원본 영상과 바이너리는 버전 관리에 포함하지 않았습니다.

```sh
# Mac에 OpenCV C++과 컴파일러가 이미 있을 때만. 설치·다운로드하지 않음.
QA_TMP="$(mktemp -d)"
OPENCV=/opt/homebrew/opt/opencv
c++ -std=c++17 -O2 -I"$OPENCV/include/opencv4" qa/mask_lk_consensus.cpp \
  -L"$OPENCV/lib" -lopencv_core -lopencv_imgproc -lopencv_video -lopencv_calib3d \
  -o "$QA_TMP/cut-qa-mask-lk-consensus"
nice -n 12 python3 -B qa/check_mask_lk_consensus.py "$QA_TMP/cut-qa-mask-lk-consensus"
# 전체 고정 평가에는 위 명령 뒤 아래 순서로 원본 파일 10개를 전달:
# duck ball dive pivot caterpillar snail rabbit butterfly pendula squirrels
```

## 독립 대조: CSRT 상자 추적 후보 (앱에는 반영하지 않음)

같은 로컬 OpenCV 4.11에 있던 [CSRT](https://docs.opencv.org/5.0/main_modules/classcv_1_1TrackerCSRT.html)
경로도 따로 시험했습니다. 희소 특징점을 쓰는 LK와 달리 상자 전체의
위치·크기를 찾습니다. 순방향으로 첫 원본 패치와 계속 같은지 검사한 뒤,
마지막 상자에서 새 트래커로 전체 역방향도 돌려 일치해야 결과를 남깁니다.
각도 추정, 재획득, 가려진 구간 보간을 하지 않습니다.

독립적인 합성 이동·크기 변화 자료에서 중심 최대 1.581px, 배율 최대 오차
0.0857을 확인했습니다. 회색으로 가린 첫 프레임인 표본 7에서 거절했습니다.
그 뒤 고정 코드·기준으로 같은 10개 원본을 비교한 결과 **완전 통과 0편,
일부 미달 1편, 거절 9편**입니다. 토끼만 궤적을 반환했으나 108·120번
표식이 어긋났고, IoU 중앙값 0.756과 최대 중심 7.616px를 기록했습니다.
대부분은 첫 원본 패치와의 일치가 끊겼거나 시작 마스크 내 신호 자체가
부족했습니다. 새로 완전 통과한 원본이 없어 이 방법은 앱에 넣지 않았습니다.

```sh
QA_TMP="$(mktemp -d)"
OPENCV=/opt/homebrew/opt/opencv  # 기존 설치만 사용
c++ -std=c++17 -O2 -I"$OPENCV/include/opencv4" qa/mask_csrt_consensus.cpp \
  -L"$OPENCV/lib" -lopencv_core -lopencv_imgproc -lopencv_tracking \
  -o "$QA_TMP/cut-qa-mask-csrt-consensus"
nice -n 12 python3 -B qa/check_mask_csrt_consensus.py "$QA_TMP/cut-qa-mask-csrt-consensus"
# 고정 평가 파일 10개 순서는 위 LK 비교와 같음.
```

## 독립 대조: macOS Vision 물체 추적 (앱에는 반영하지 않음)

별도 모델을 설치하지 않고 시스템의 [Vision VNTrackObjectRequest와
VNSequenceRequestHandler](https://developer.apple.com/documentation/Vision/tracking-multiple-objects-or-rectangles-in-video)를
사용했습니다. 작업자가 처음 고른 상자와 익명 회색 프레임만 입력하고,
macOS가 보고한 신뢰도 0.80, 첫 패치와의 별도 상관도 0.55, 변위·크기 범위를
모두 충족해야 결과를 남깁니다. 신뢰도 점수를 성공률로 해석하지 않습니다.
각도를 계산하거나, 가려진 곳을 건너뛰거나, 새 대상을 식별하지 않습니다.

독립적으로 만든 합성 이동·크기 자료에서 최대 중심 오차 1.559px와 최대 배율
오차 0.0103을 확인했습니다. 완전히 가린 표본 7에서는 신뢰도가 부족해
결과를 남기지 않았습니다. 이후 같은 기준과 캡을 그대로 사용해 고정된
10개 원본을 평가했습니다. 큰 시작 상자를 정상적인 거절로 기록하도록
QA 출력 형식만 정리했으며 추적·신뢰도 조건은 변경하지 않았습니다.

**실촬영 고정 평가:** 완전 통과 0편, 일부 미달 1편, 거절 9편.
토끼가 유일하게 궤적을 반환했지만 프레임 120이 IoU 기준 미달로,
IoU 중앙값 0.790 및 최대 중심 오차 5.673px였습니다. 기존 앱에서
모든 표식을 통과한 오리도 이 후보에서는 두 번째 표본에서 거절했습니다.
실촬영에서 새로 완전 통과한 사례가 없고 제품 경로를 바꾸지 않았습니다.

```sh
# 이미 설치된 macOS 도구만 사용. 앱이나 편집 프로젝트는 실행하지 않음.
QA_TMP="$(mktemp -d)"
mkdir -p "$QA_TMP/vision-module-cache"
/usr/bin/swiftc -O -module-cache-path "$QA_TMP/vision-module-cache" \
  qa/mask_vision_consensus.swift -o "$QA_TMP/cut-qa-mask-vision-consensus"
nice -n 12 python3 -B qa/check_mask_vision_consensus.py "$QA_TMP/cut-qa-mask-vision-consensus"
# 고정 평가 파일 10개 순서는 위 LK 비교와 같음.
```

## Tracker-independent representability audit (geometric targets only)

Before trying another tracker on the same labels, distinguish **pose estimation**
from whether the native mask model can represent the annotated target at all.
This check uses only the existing rights-cleared **ball, double pendula and pivot
blade** fixture annotations. It does not inspect faces, identities, footage,
or run any tracker. It is not a new independent camera recording or a tracking
accuracy result. The threshold remains IoU ≥0.65.

An axis-aligned fixed-size rectangle of width w and height h has maximum IoU
against a target rectangle a × b at identical centers:
intersection = min(w,a) × min(h,b). For a uniform scale/rotation mask, the
minimum axis-aligned envelope area is 0.65²wh (the native scale floor), and its
maximum is 1.65²(w+h)²/2. Its aspect ratio also cannot exceed max(w/h,h/w).
Even allowing arbitrary zoom and perfect center, if target aspect ratio exceeds
that limit by ratio R, maximal IoU is no higher than 1/(2√R−1): equal-area,
centered boxes maximize overlap for fixed aspect ratios. The minimum of these
area and aspect bounds is a generous upper bound; the actual model is more
constrained by angle and key count.

| geometric fixture | impossible translation samples (even centered) | impossible similarity samples (upper bound <0.65) |
|---|---:|---:|
| rolling ball | 11/11 | 8/11 (frames 27–90) |
| double pendula | 6/11 (frames 24,36,48,72,84,108) | 6/11 (same frames) |
| pivoting blade envelope | 0/11 | 0/11 (not necessarily trackable) |

The ball's starting mask is 20 × 20px while the first reference is 14 × 14px:
fixed shape IoU cannot exceed 0.49 even at initialization. At a later 7 × 7px
reference, the minimum similarity envelope is 13 × 13px, so IoU cannot exceed
49/169 ≈0.290. The two pendulum arms change their combined silhouette; the
95 × 96px seed is nearly square and the rotated/similarity envelope cannot
become elongated enough (for frame 84, IoU upper bound ≈0.532). Pivoting blades,
in contrast, are not geometrically ruled out; failure still concerns observed
appearance and tracking evidence. This audit does not replace the prior
measured tracker outcomes or relax their acceptance criteria.

Next product work requires independently editable width and height (or
contour/keyframe geometry) per time sample with a safe representable scale
range, **then** an independent rights-cleared geometric camera holdout with
varying scale, articulated motion, lighting, temporary occlusion and
frame-by-frame target geometry. An accurate localization-only tracker alone
cannot satisfy the ball/pendula test with the current representation.
A future detector or segmentation model would require separately approved
installation/testing; the installed LK, CSRT and Vision routes did not add
a fully passing case. No new tracker or unsupported automatic reacquisition
behavior is enabled by this audit.

`python3 -B -m unittest qa.test_mask_geometry_representability`

### Full ten-fixture geometry-only audit and next implementation gate

The same arithmetic was run on the saved **box dimensions only** for all ten
licensed fixtures, including non-geometric animal motion as anonymous numeric
rectangles. No source footage was accessed, no threshold was fitted, and no
case is scored as a new tracker success. Use the existing native base width/
height minimum 0.05 of the source extent. Only annotated visible samples
are counted; the five wholly submerged samples are not geometrically scored.

| Fixture | Visible annotations | Fixed translation impossible | Uniform similarity impossible |
|---|---:|---:|---:|
| Duck | 10 | 0 | 0 |
| Ball | 11 | 11 | 8 |
| Diving duck | 6 | 1 | 0 |
| Pivoting blades | 11 | 0 | 0 |
| Caterpillar | 11 | 11 | 5 |
| Snail | 9 | 1 | 0 |
| Rabbit | 11 | 0 | 0 |
| Butterfly | 11 | 1 | 0 |
| Double pendula | 11 | 6 | 6 |
| Squirrels | 11 | 1 | 0 |

The three similarity-impossible cases are the ball, caterpillar (shape
elongation) and pendula. In the seven others the upper bound does not rule out
a successful result; it is not proof that a pose or algorithm can achieve it.
Existing measured camera success remains one fully passing original.

A safe independent-extent implementation requires the following separate
gates rather than adding a field to just the inspector or tracker:

1. Native canonical `maskExtentKeys` (2–15 keys, normalized source-plane width
   and height independently in [0.01, 1], exact ascending normalized frame
   offsets including zero, source-frame clock). Pair keys with existing
   center keys by identical times; reject inconsistent or unknown schema,
   and initially reject similarity rotation/scale, polygon/compound masks,
   source-retiming, resize/crop, feather, inverted masks and per-frame edits
   in this new mode. Existing masks without extent keys remain untouched.
2. Native validator and browser normalizer preserve the exact field; preview
   interpolates the two extents, export uses same linear clock in alpha
   coverage (including preview/alpha and range output). Set explicit output
   resource budget as for similarity. Add synthetic independently known
   horizontal expansion and vertical contraction, fractional cut-boundary
   and save/reopen/actual output parity.
3. Audit the editor's split/trim/move/duplicate/ripple and history paths
   before allowing this mode: refuse incompatible operations explicitly
   rather than quietly dropping or retiming keys. Add exact-approval MCP
   validation; extend project ZIP and unsupported XML/EDL/external exchange
   warnings. Existing native similarity fields are checked in 23 Python
   modules and additional JavaScript edit/export gates, so a one-field
   renderer/inspector patch would not satisfy the lossless editing contract.
4. Only after the representation is verified, add an opt-in detector that
   estimates actual independent visible bounds (not a uniform-scale
   tracking variant). Freeze parameters using generated geometric textures;
   require independent rights-cleared camera footage of a marked object
   changing its apparent width and height, known non-identity ground-truth
   boxes from independent annotators and negatives (nearby similar marks,
   occlusion, disappearance, and normal unchanged frames). Compare every
   annotated frame and publish no partial keys on low confidence. Do not
   count a fit to the existing ten fixtures, or interpolation over missing
   observations, as success.

The prerequisite native representation has not been implemented by this
audit; no tracking feature completion is claimed. Existing camera footage
cannot establish independent holdout behavior of a new detector; a fresh
rights-cleared geometric camera recording and independent labels are needed.
## QA-only chromatic extent candidate (not product tracking)

The previous geometry audit identified cases that a fixed-aspect pose cannot
represent. The native translation and similarity trackers additionally decode
grayscale, use an interior template, and can refuse a visible uniform-color
object even when its boundary is clear and moves. A separate synthetic-only
candidate tests whether an explicit chromatic component can return independently
varying width and height for **visible geometric rectangles**. It neither seeks
a person's identity nor reconstructs pixels hidden behind an occlusion.

Run `nice -n 12 python3 -B qa/check_mask_chromatic_extent.py` (existing FFmpeg
only, no downloads). The script creates every source in memory, writes only
temporary lossless synthetic baseline clips, and does not accept media paths.
The fixed candidate uses first-seed chroma, one substantial connected component,
95% rectangular occupancy, and bounded center/extent change. Any failed frame
discards the entire result; there is no partial output or inferred re-acquisition.

| Independent generated case | Candidate | Existing translation | Existing similarity |
|---|---|---|---|
| Development: red rectangle grows horizontally/shrinks vertically | 12/12 exact boxes | weakSeed at 0 | seedResolution |
| Separate synthetic test: blue rectangle shrinks horizontally/grows vertically | 12/12 exact boxes | weakSeed at 0 | seedResolution |
| Same-color distractor at frame 6 | refused at 6 | not run | not run |
| Interior occluding stripe at frame 6 | refused at 6 | not run | not run |
| Neutral chroma seed | refused at seed | not run | not run |

Both baseline modes invoke native tracker functions on the same RGB frames
encoded losslessly. Exact boxes are compared against generation parameters,
not against estimated masks. This is a deliberately easy, controlled
representability counterexample, **not a blind real-world holdout**: geometry,
colors and backgrounds are generated by the QA code. It cannot distinguish an
edge occluder that changes a rectangle's visible extent smoothly from actual
shape shrinkage, similar colored backgrounds, color drift or illumination,
texture, and non-rectangular or articulated objects. Therefore the candidate
is not integrated, does not amend the existing abstention policy, and cannot
support a claim of real-camera improvement. No frozen ten-camera clips were
rerun, tuned on or modified; their existing 1 complete / 1 partial / 8 refused
result remains the actual native evidence.

### Frozen real geometric comparison (no retuning)

After the synthetic-only candidate was frozen in commit `9aa76eb`, it was
run **once** on the previously reviewed, rights-cleared ball, double-pendulum,
and vertical-blade cases above. The input original hashes were verified.
Exactly the existing native QA source segments and 320×180/30fps H.264 stage
were used, then decoded at the candidate's fixed 144×96 RGB and 6fps analysis
size (area scaling). The existing seed box was converted to nearest integer
analysis coordinates; no annotation or candidate threshold changed. The
evaluation script imports the frozen function unchanged. Any returned result
would be measured against the unchanged 30fps labels using the original
IoU ≥0.65 / center ≤10px criteria; no results returned.

| Actual camera case | Decoded samples | Frozen candidate | Existing native modes (prior browser evidence) |
|---|---:|---|---|
| Moving black ball | 20 | refused: seed (insufficient interior samples) | both refused |
| Double pendula | 27 | refused: seedVariation | both refused |
| Vertical blade array | 27 | refused: seedVariation | both refused |

Complete 0, partial 0, refused 3; no IoU computed for refused outputs.
This is a scope failure, not a measurement of zero localization error.
The small downscaled ball cannot supply the fixed seed sample count; the
two articulated assemblies are not uniform chroma rectangular interiors.
The synthetic success therefore does **not** generalize even to the three
reviewed geometric cases. None of the candidate's gates was weakened and it
is not an application mode. No changes to the frozen ten-case native result.

Reproduce with existing local fixture files only (exact SHA checked):
`nice -n 12 python3 -B qa/check_mask_chromatic_real_camera.py BALL_WEBM PENDULA_WEBM PIVOT_WEBM`.
No frames, generated videos, paths or user media are committed.
