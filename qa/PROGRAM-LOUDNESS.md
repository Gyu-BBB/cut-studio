# 프로그램 음량 측정

형식 선택의 **전체 프로그램 음량 측정** 또는 마커·구간의 **구간 프로그램
음량 측정**은 영상 파일을 만들지 않고, 기존 48 kHz PCM24 스테레오
WAV 경로와 동일한 최종 편집 믹스를 임시로 만들어 측정합니다. 트랙/클립
음량, 음소거·솔로, 오디오 효과와 마스터 리미터가 반영된 뒤이며, 별도
음량 정상화와 AAC 인코딩보다 앞 단계입니다. 앱의 일반 재생 피크 미터와
다릅니다. EBU R128 통합 LUFS, LRA와 인터샘플 트루 피크(dBTP)를 FFmpeg
`ebur128`로 측정합니다. [EBU R128](https://tech.ebu.ch/docs/r/r128-2014.pdf)

전체 타임라인 120초 및 오디오가 있는 32개 클립까지입니다. 무음과 통합
음량 게이트 경계 이하는 통합 음량을 표시하지 않습니다. 0.4초 미만에는
트루 피크만, 3초 미만에는 LRA를 표시하지 않습니다. 별도 정상화/재생
미터/방송 장비 인증이 아니며 측정값에 따라 프로젝트를 바꾸지 않습니다.

```sh
python3 -B -m unittest qa.test_program_loudness qa.test_audio_stems
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_program_loudness_browser.cjs
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_audio_stems_cancel_browser.cjs
```

맥 Chrome에서 두 레벨의 1 kHz 스테레오 합성 신호로 전체와 구간의
실제 WAV를 별도 FFmpeg 명령과 분석식으로 대조했습니다. 완전한 400ms
방송 음량 블록의 평균 전력, 스테레오 사인파 트루 피크와 두 레벨의
LRA가 각각 0.2 LU / 0.06 dBTP / 0.2 LU 안에서 일치했습니다.


## 단일 트랙 음량

**트랙 관리**에서 오디오가 포함된 트랙 하나를 지정해서 전체 또는 앞서
표시한 구간의 음량을 측정할 수 있습니다. 이 측정은 일반 WAV와 달리
트랙 스템과 같은 Float32 신호를 사용하며, 트랙·클립 이득과 오디오
효과, 음소거·솔로는 적용하되 마스터 리미터와 음량 정상화는 제외합니다.
따라서 0 dBTP를 넘는 트랙을 클리핑하지 않고 보고할 수 있습니다.
전체 30초, 오디오 포함 6트랙·24클립의 스템 제한을 사용하며, 다른
트랙은 렌더하지 않고 ZIP이나 WAV를 발행하지 않습니다.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_track_loudness_browser.cjs
```

맥 Chrome에서 선택한 트랙의 결과를 실제 전체·구간 Float32 ZIP에서
따로 분석한 결과와 정확히 대조했습니다. 스테레오 합성 신호가 약
+2.9 dBTP를 그대로 표시했고, 별도 트랙의 -6 dB 게인과 음소거·솔로
제외도 확인했습니다.
