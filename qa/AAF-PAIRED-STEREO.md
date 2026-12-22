# 오프라인 AAF 스테레오 L/R

오프라인 AAF 내보내기에서 **스테레오 원본의 L/R 채널을 별도
오프라인 트랙으로 기록**을 켤 수 있습니다. 검증된 48 kHz PCM16/PCM24 스테레오
WAV 원본 두 개까지 최대 네 컷, 24/25/30 fps, 검증한 선형 전환과 고정 게인 외 효과가 없는
기존 오프라인 타임라인만 지원합니다. 트랙 게인은 좌우에 같은 값으로만 보존합니다. 기본 AAF 내보내기는 그대로입니다.

[AMWA AS‑01 §7.8](https://static.amwa.tv/as-01-aaf-edit-protocol-spec.pdf#page=15)에
따라 CompositionMob, MasterMob과 SourceMob이 물리 트랙 번호 1/2에
해당하는 두 모노 트랙을 갖습니다. SourceMob은 슬롯에 연결된 개별
PCMDescriptor를 MultipleDescriptor에 넣습니다. 파일 위치·원본 이름과
내장 미디어는 제공하지 않습니다. 좌우 컷 경계, 소스 범위, 오디오
규격과 두 트랙의 공통 소스를 확인한 경우만 각각의 등록 스테레오 WAV로
재연결하며, 한쪽의 편집점이나 연결 원본이 다르면 거절합니다. 원본의 실제
내용이 맞는지는 사용자가 직접 확인해야 합니다.

```sh
CUT_STUDIO_AAF_PYTHON=/path/to/optional-pinned/python \
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_aaf_paired_stereo_browser.cjs
# 같은 준비에서 원본 2개, 4컷도 시험:
CUT_STUDIO_AAF_PYTHON=/path/to/optional-pinned/python CUT_STUDIO_QA_AAF_MULTI_STEREO=1 \
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_aaf_paired_stereo_browser.cjs
```

Mac Chrome에서 다른 톤과 이득을 가진 좌우 채널의 원본 한 개를
두 구간으로 나눈 경우와 원본 두 개의 네 컷을 재가져오고, 저장·재열기 뒤 PCM24
출력의 19,200 / 46,080 스테레오 샘플 프레임이 원래 프로젝트 출력과 동일한지
검증합니다. 독립 pyaaf2 구조 검사 및 원본 샘플별 좌우 레벨 확인을
포함합니다. Adobe/Avid 등 외부 편집기에서의 호환성은 확인하지
않았으며 모든 스테레오 AAF의 가져오기·내보내기를 뜻하지 않습니다.


## 좌우 공통 트랙 게인

좌우 각 물리 트랙의 Sound Sequence를 AS-01 §12.17 Mono Audio Gain
OperationGroup으로 감싸며, 두 ConstantValue 진폭 배수가 정확히 같아야
합니다. 값은 −36~+12 dB의 0.1 dB 단위에서 기존 WAV 렌더에 쓰는
정확한 진폭 계수로 표현할 수 있는 것만 받아들입니다. 좌우가 다르거나
한쪽만 게인이 있는 파일은 새 편집 프로젝트를 만들지 않습니다.

위 다중 원본 시험에서 `CUT_STUDIO_QA_AAF_STEREO_GAIN=1`도 켜면 −2 dB
트랙 게인과 두 원본·네 컷을 동시에 확인합니다. 좌우 각각의 실제 PCM
샘플, 같은 분수 (99291/125000) 파라미터 및 다른 우측 게인 거절을
검증합니다.


## 좌우 공통 클립 게인

각 시퀀스의 대응 클립에도 표준 Mono Audio Gain을 동일한 상수로 기록할
수 있습니다. 네이티브 스테레오 원본의 클립 음량 0~2배를 여섯 자리
이내에서 보존합니다. 트랙 게인을 함께 쓰면 두 AAF 분수의 정확한 곱이
기존 WAV 렌더 계수와 같아야 합니다. 단순 반올림이 필요한 경우,
좌우 게인이 다른 경우, 전환 및 다른 효과는 거부합니다.

`CUT_STUDIO_QA_AAF_STEREO_CLIP_GAIN=1`을 켜면 두 스테레오 원본의
네 컷에 대해 0.5배, 1.25배, 무음, 기본값 및 선택형 −2 dB 트랙
게인의 원문 구조와 실제 PCM 출력을 시험할 수 있습니다.

## 좌우 공통 선형 오디오 전환

두 스테레오 컷 사이에서 한 개의 선형 크로스페이드만 이어서 편집할 수
있습니다. 두 물리 채널 모두에 AS‑01 §12.19 기본 선형
MonoAudioDissolve Transition을 만들며, 같은 길이·중앙 컷 대체점·원본을
갖는 경우만 가져옵니다. 두 모노 신호 각각의 샘플 위치에서 전환 진입
진폭을 n/N, 진출 진폭을 1−n/N으로 계산합니다. 새로운 전환, 등전력 곡선,
클립이나 트랙 게인과의 결합은 지원하지 않습니다.

`CUT_STUDIO_QA_AAF_MULTI_STEREO=1 CUT_STUDIO_QA_AAF_STEREO_DISSOLVE=1`
시험은 두 스테레오 원본의 3,840샘플 중첩, 좌우 동일 1,920샘플 대체점,
19,200 스테레오 PCM24 프레임의 일치, 우측만 다른 대체점 거절을 검증합니다.

## 스테레오 PCM24

같은 프로젝트에서 원본마다 다른 16·24비트 PCM을 사용할 수 있습니다.
각 원본의 왼쪽·오른쪽 PCMDescriptor가 같은 샘플 비트 수, 블록 정렬,
초당 바이트 수를 제공해야 하며, 재연결할 등록 WAV도 같은 비트 수와
전체 샘플 길이를 만족해야 합니다. 확인 화면과 타이밍 CSV에 비트 수를
표시합니다. 이전에 등록된 PCM16 원본은 기존 증명값으로도 연결됩니다.

`CUT_STUDIO_QA_AAF_MULTI_STEREO=1 CUT_STUDIO_QA_AAF_STEREO_PCM24=1`
시험은 같은 길이지만 비트 수가 다른 스테레오 원본 두 개, 각 좌우
원본 샘플과 46,080 스테레오 PCM24 프레임 출력, 그리고 16비트 이하로
줄이면 보존되지 않는 샘플을 검증합니다. PCM24를 요구하는 슬롯에 같은
길이의 PCM16 파일을 고를 수 없으며 서버에서도 거절합니다.
