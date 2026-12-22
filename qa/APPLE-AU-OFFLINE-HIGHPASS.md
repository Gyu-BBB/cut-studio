# 선택형 Apple AUHiPass WAV 사본

Apple Silicon macOS에 설치된 Apple의 AUHiPass 오디오 유닛
(`aufx/hpas/appl`)만 사용합니다. 차단 주파수는 80, 120, 250 Hz 중
하나이며 공명 파라미터는 0 dB로 고정합니다. 브라우저나 일반 앱 실행은
작업기를 설치하거나 컴파일하지 않습니다. 기존 Apple EQ 작업기는 교체하지
않습니다. [Apple 기본 제공 오디오 유닛 목록](https://developer.apple.com/library/archive/documentation/MusicAudio/Conceptual/CoreAudioOverview/SystemAudioUnits/SystemAudioUnits.html)

별도 작업기 설치는 소스에서 직접 검토한 Apple Silicon 환경에서 다음
명령으로 할 수 있습니다. 이 테스트에서는 실제 설치본이 아니라 격리된
소스 디렉터리에서 실행했습니다.

```sh
python3 -I -B apple_eq_local.py --build-highpass
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_apple_highpass_asset_browser.cjs
```

등록된 10초 이하 48 kHz PCM16/PCM24 스테레오 WAV를 새 PCM24 WAV
사본으로 저장합니다. 선택한 원본과 필터 설정을 확인한 뒤 사용자가
사본 생성에 동의해야 합니다. 잘못된 작업기 확인값, 클리핑, 기존 Apple
필터 결과의 재입력은 거절됩니다. 새 사본에 원본 ID, 실제 입력 PCM
확인값, 차단 주파수, 공명 및 샘플 수를 기록하지만 처리 결과는 렌더된
WAV이며 타임라인 플러그인으로 연결하지 않습니다. 임의 외부 AU/VST3나
실시간 호스트 기능이 아닙니다.

Mac Chrome 테스트는 세 차단 주파수 모두에서 24,000 스테레오 샘플,
AU 작업기 직접 Float32 출력과 WAV 재읽기 사이 ±0.5 PCM24 LSB,
20 Hz 감소 20 dB 이상 및 1 kHz 유지 0.3 dB 이내를 확인합니다.

## 이전 필터 설정 다시 사용

저장·재열기 후 **이전 하이패스 사본**을 선택하면 등록 원본과 80/120/250
Hz 설정을 복구합니다. 다시 승인해야 새 사본이 만들어지며 이전 사본의
가공된 PCM을 다시 필터에 넣지 않습니다. 등록 원본이 똑같은 길이와
포맷으로 교체됐더라도 저장한 입력 PCM 확인값과 다르면 처리를 중단하고
새 결과를 발행하지 않습니다. 실제 Mac Chrome에서 같은 설정의 재출력과
변경한 차단 주파수의 재출력을 각각 기존 독립 기준 WAV와 바이트 단위로
확인했습니다. 같은 길이의 다른 PCM은 거절했고 원본을 되돌린 뒤에는
다시 정상 처리됐습니다.

## 작업기 실패와 시간 초과

사본은 워커가 정상 종료하고 실제 스테레오 PCM24 WAV를 다시 검사해
샘플 수가 맞을 때만 등록됩니다. PCM 전체가 나왔더라도 워커가 오류로
종료되거나 15초 안에 끝나지 않으면 원본·프로젝트·미디어 목록을 바꾸지
않습니다. 이후 정상 워커 요청은 다시 수행할 수 있습니다.

격리된 Mac 임시 체크아웃에서 AUHiPass를 실제 실행한 테스트 전용
작업기가 유효한 PCM을 쓴 뒤 오류 종료하거나 대기하도록 만들어,
Chrome에서 두 실패와 정상 재시도를 확인할 수 있습니다. 이 작업기와
실패 제어는 제품이나 사용자 설치본에 들어가지 않습니다.

```sh
CUT_STUDIO_QA_DISPOSABLE_AU=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
node qa/test_apple_au_worker_failure_browser.cjs
```
